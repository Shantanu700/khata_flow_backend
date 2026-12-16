from datetime import date, datetime
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from modules.ledger.choices import EntryKind
from modules.ledger.services import record_entry
from modules.notifications import fcm, jobs
from modules.notifications.models import Device, Notification
from modules.shops.models import Shop

MONDAY_FIRST = date(2026, 6, 1)


def at(hour: int, day: date = MONDAY_FIRST) -> datetime:
    return timezone.make_aware(datetime(day.year, day.month, day.day, hour, 30))


@pytest.fixture
def sent(monkeypatch) -> list:
    sent: list = []
    monkeypatch.setattr(fcm, "send", sent.append)
    return sent


@pytest.fixture
def api(shop) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=shop.owner).key}")
    return client


def test_each_job_fires_once_when_its_condition_holds(shop, sharma, ramu, aata, sent):
    record_entry(shop, EntryKind.CREDIT_GIVEN, party=sharma, amount=Decimal("500"), occurred_on=date(2026, 4, 15))
    record_entry(shop, EntryKind.ATTENDANCE, party=ramu, occurred_on=date(2026, 5, 10))

    assert jobs.run(at(8)) == 0
    assert jobs.run(at(10)) == 3  # low stock (from 09), salary due (the 1st), collect payments (Monday)
    rows = {n.kind: n for n in Notification.objects.all()}
    assert rows["LOW_STOCK"].target == "/stock" and rows["LOW_STOCK"].params == {
        "count": "1",
        "items": "Aashirvaad Aata 5kg",
    }
    assert rows["SALARY_DUE"].target == f"/staff/{ramu.pk}" and rows["SALARY_DUE"].params == {
        "count": "1",
        "total": "₹290",
    }
    assert (
        rows["COLLECT_PAYMENTS"].target == f"/customer/{sharma.pk}"
        and rows["COLLECT_PAYMENTS"].params["total"] == "₹500"
    )
    assert jobs.run(at(10)) == 0 and len(sent) == 3

    assert jobs.run(at(11)) == 1 and Notification.objects.get(kind="ATTENDANCE").params == {"count": "1"}
    assert jobs.run(at(21)) == 0  # nothing happened today
    record_entry(shop, EntryKind.CREDIT_GIVEN, party=sharma, amount=Decimal("100"), occurred_on=MONDAY_FIRST)
    assert jobs.run(at(21)) == 1
    assert Notification.objects.get(kind="DAY_SUMMARY").params == {"credit": "₹100", "payment": "₹0", "items": "0"}


def test_nothing_when_all_is_well(shop, sharma, ramu, sent):
    record_entry(shop, EntryKind.CREDIT_GIVEN, party=sharma, amount=Decimal("500"), occurred_on=date(2026, 4, 15))
    record_entry(shop, EntryKind.PAYMENT_RECEIVED, party=sharma, amount=Decimal("100"), occurred_on=date(2026, 5, 20))
    record_entry(shop, EntryKind.ATTENDANCE, party=ramu, occurred_on=MONDAY_FIRST)
    assert jobs.run(at(10)) == 0 and jobs.run(at(11)) == 0  # paid within 30 days; attendance marked; no salary earned


def test_push_text_is_in_the_shop_language(shop):
    n = Notification(shop=shop, kind="SALARY_DUE", params={"count": "2", "total": "₹1,200"}, target="/staff")
    assert fcm.text(n) == ("Tankhwah baaki", "2 staff ki pichhle mahine ki ₹1,200 tankhwah baaki hai.")


def test_inbox_api(api, shop, settings, sent):
    other = Shop.objects.create(
        owner=get_user_model().objects.create_user(username="other", password="x-pass-123"), name="Other"
    )
    mine = Notification.objects.create(shop=shop, kind="LOW_STOCK", params={}, target="/stock", key="a")
    Notification.objects.create(shop=shop, kind="ATTENDANCE", params={}, target="/staff", key="b")
    theirs = Notification.objects.create(shop=other, kind="LOW_STOCK", params={}, target="/stock", key="a")

    body = api.get("/api/v1/notifications/").json()
    assert body["unread"] == 2 and [r["id"] for r in body["results"]] == [mine.pk + 1, mine.pk]
    assert api.put(f"/api/v1/notifications/{theirs.pk}/read/").status_code == 404
    assert api.put(f"/api/v1/notifications/{mine.pk}/read/").status_code == 200
    assert api.get("/api/v1/notifications/").json()["unread"] == 1
    assert api.put("/api/v1/notifications/read-all/").status_code == 200
    assert api.get("/api/v1/notifications/").json()["unread"] == 0
    assert Notification.objects.get(pk=theirs.pk).read_at is None
    assert api.patch(f"/api/v1/notifications/{mine.pk}/read/").status_code == 405

    device = {"token": "fcm-token-1", "platform": "ANDROID"}
    assert api.put("/api/v1/notifications/devices/", device, format="json").status_code == 200
    assert api.put("/api/v1/notifications/devices/", device, format="json").status_code == 200
    assert Device.objects.get().shop == shop
    assert api.post("/api/v1/auth/logout/").status_code == 201 and not Device.objects.exists()

    settings.CRON_SECRET = "cron-secret"
    run = APIClient()
    assert run.post("/api/v1/notifications/run/").status_code == 403
    assert run.post("/api/v1/notifications/run/", HTTP_X_CRON_SECRET="wrong").status_code == 403
    assert run.post("/api/v1/notifications/run/", HTTP_X_CRON_SECRET="cron-secret").status_code == 201
