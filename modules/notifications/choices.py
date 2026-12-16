from django.db import models


class Platform(models.TextChoices):
    ANDROID = "ANDROID"
    WEB = "WEB"


class NotificationKind(models.TextChoices):
    LOW_STOCK = "LOW_STOCK"
    ATTENDANCE = "ATTENDANCE"
    DAY_SUMMARY = "DAY_SUMMARY"
    SALARY_DUE = "SALARY_DUE"
    COLLECT_PAYMENTS = "COLLECT_PAYMENTS"
