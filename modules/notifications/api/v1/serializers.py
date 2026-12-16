from rest_framework import serializers

from modules.notifications.choices import Platform
from modules.notifications.models import Notification


class DeviceSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=512)
    platform = serializers.ChoiceField(choices=Platform.choices)


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "kind", "params", "target", "read_at", "created_at")
