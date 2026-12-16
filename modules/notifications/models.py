from django.db import models

from modules.notifications.choices import NotificationKind, Platform
from modules.shops.models import Shop

# Plain models, not ModelBase: dead tokens and old rows are deleted for real, nothing points at them.


class Device(models.Model):
    "An FCM registration token of one of the shop's phones or browsers."

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="devices")
    token = models.CharField(max_length=512, unique=True)
    platform = models.CharField(max_length=16, choices=Platform.choices)
    updated_at = models.DateTimeField(auto_now=True)


class Notification(models.Model):
    """The inbox row; a push is only its alert. Clients draw the text from `kind` and `params` in their own
    language, and open `target`, an app route such as /customer/12."""

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=32, choices=NotificationKind.choices)
    params = models.JSONField(default=dict)
    target = models.CharField(max_length=64)
    # One per kind and day, e.g. ATTENDANCE:2026-12-16, so a repeated cron run sends nothing twice.
    key = models.CharField(max_length=64)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["shop", "key"], name="notification_once_per_key")]
