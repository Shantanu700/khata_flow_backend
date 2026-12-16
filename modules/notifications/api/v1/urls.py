from django.urls import path

from modules.notifications.api.v1.views import (
    DeviceAV,
    NotificationListAV,
    NotificationReadAllAV,
    NotificationReadAV,
    RunAV,
)

urlpatterns = [
    path("", NotificationListAV.as_view()),
    path("devices/", DeviceAV.as_view()),
    path("read-all/", NotificationReadAllAV.as_view()),
    path("run/", RunAV.as_view()),
    path("<int:pk>/read/", NotificationReadAV.as_view()),
]
