import hmac

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied

from base.decorators import extend_response
from base.pagination import DefaultPagination
from base.views import BaseAV
from modules.notifications import jobs
from modules.notifications.api.v1.serializers import DeviceSerializer, NotificationSerializer
from modules.notifications.models import Device
from modules.shops.services import shop_for


class DeviceAV(BaseAV):
    "Register this phone's or browser's FCM token for the shop; PUT again whenever the token changes."

    http_method_names = ["put", "options"]

    @extend_schema(request=DeviceSerializer, responses={200: OpenApiTypes.OBJECT})
    def put(self, request):
        body = DeviceSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        Device.objects.update_or_create(
            token=body.validated_data["token"],
            defaults={"shop": shop_for(request.user), "platform": body.validated_data["platform"]},
        )
        return self.success("Device saved.")


class NotificationListAV(BaseAV):
    "The shop's inbox, newest first, with `unread`: how many are not read yet."

    http_method_names = ["get", "options"]

    @extend_response(NotificationSerializer(), paginated=True)
    def get(self, request):
        rows = shop_for(request.user).notifications.all()
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        response = paginator.get_paginated_response(NotificationSerializer(page, many=True).data)
        response.data["unread"] = rows.filter(read_at__isnull=True).count()
        return response


class NotificationReadAV(BaseAV):
    http_method_names = ["put", "options"]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def put(self, request, pk: int):
        row = get_object_or_404(shop_for(request.user).notifications, pk=pk)
        if row.read_at is None:
            row.read_at = timezone.now()
            row.save(update_fields=["read_at"])
        return self.success("Marked as read.")


class NotificationReadAllAV(BaseAV):
    http_method_names = ["put", "options"]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def put(self, request):
        shop_for(request.user).notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
        return self.success("All marked as read.")


class RunAV(BaseAV):
    "Called by the cron Worker with the X-Cron-Secret header; creates and pushes what is due now."

    authentication = False

    @extend_schema(request=None, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        secret = request.headers.get("X-Cron-Secret", "")
        if not settings.CRON_SECRET or not hmac.compare_digest(secret, settings.CRON_SECRET):
            raise PermissionDenied("Wrong cron secret.")
        return {"created": jobs.run()}
