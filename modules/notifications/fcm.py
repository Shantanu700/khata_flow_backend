"FCM HTTP v1: one message per device token. Failures are logged and dropped; the inbox row stays."

import json
import logging
import time
from functools import cache
from urllib.parse import quote

import httpx
from django.conf import settings
from google.auth import crypt, jwt

from modules.i18n.catalogs import catalog
from modules.notifications.models import Device, Notification

log = logging.getLogger(__name__)
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_token: dict = {"value": "", "expires": 0.0}


@cache
def _account() -> dict:
    return json.loads(settings.FCM_SERVICE_ACCOUNT)


def _access_token() -> str:
    "An OAuth token from the service account's signed JWT, reused until a minute before it expires."
    if _token["expires"] - 60 > time.time():
        return _token["value"]
    account, now = _account(), int(time.time())
    claims = {
        "iss": account["client_email"],
        "scope": SCOPE,
        "aud": account["token_uri"],
        "iat": now,
        "exp": now + 3600,
    }
    assertion = jwt.encode(crypt.RSASigner.from_service_account_info(account), claims).decode()
    reply = httpx.post(
        account["token_uri"],
        data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
        timeout=10,
    )
    reply.raise_for_status()
    _token.update(value=reply.json()["access_token"], expires=now + reply.json()["expires_in"])
    return _token["value"]


def text(notification: Notification) -> tuple[str, str]:
    words = catalog(notification.shop.preferred_language)
    body = words[f"notify.{notification.kind}.body"]
    for name, value in notification.params.items():
        body = body.replace(f"{{{name}}}", value)
    return words[f"notify.{notification.kind}.title"], body


def send(notification: Notification) -> None:
    devices = list(notification.shop.devices.all())
    if not settings.FCM_SERVICE_ACCOUNT or not devices:
        return
    title, body = text(notification)
    data = {"id": str(notification.pk), "target": notification.target}
    link = f"{settings.WEB_APP_URL}/?open={quote(notification.target)}&n={notification.pk}"
    try:
        url = f"https://fcm.googleapis.com/v1/projects/{_account()['project_id']}/messages:send"
        headers = {"Authorization": f"Bearer {_access_token()}"}
        for device in devices:
            message = {"token": device.token, "notification": {"title": title, "body": body}, "data": data}
            # The app makes the "default" channel; a browser opens `link` on a click.
            message["android"] = {"notification": {"channel_id": "default"}}
            message["webpush"] = {"fcm_options": {"link": link}}
            reply = httpx.post(url, headers=headers, json={"message": message}, timeout=10)
            # 404 UNREGISTERED: the app was removed or the token replaced; it never comes back.
            if reply.status_code == 404:
                Device.objects.filter(pk=device.pk).delete()
            elif reply.is_error:
                log.warning("FCM %s for device %s: %s", reply.status_code, device.pk, reply.text[:200])
    except (httpx.HTTPError, KeyError, ValueError):
        log.exception("FCM send failed for notification %s", notification.pk)
