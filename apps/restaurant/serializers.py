from rest_framework import serializers
from common.serializers import ModelSerializer
from .models import RestaurantSettings, AuditLog, ContactMessage


class SettingsSerializer(ModelSerializer):
    openingTime = serializers.TimeField(source="opening_time", format="%H:%M")
    closingTime = serializers.TimeField(source="closing_time", format="%H:%M")
    orderingEnabled = serializers.BooleanField(source="ordering_enabled")

    class Meta:
        model = RestaurantSettings
        fields = [
            "name",
            "email",
            "phone",
            "address",
            "description",
            "openingTime",
            "closingTime",
            "orderingEnabled",
        ]

    def validate(self, data):
        if data.get("opening_time", self.instance.opening_time) >= data.get(
            "closing_time", self.instance.closing_time
        ):
            raise serializers.ValidationError(
                "Closing time must be after opening time."
            )
        return data


class AuditSerializer(ModelSerializer):
    actor = serializers.CharField(
        source="actor.username", read_only=True, default="System"
    )
    at = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = AuditLog
        fields = ["id", "actor", "action", "resource", "resource_id", "at"]


class ContactSerializer(ModelSerializer):
    class Meta:
        model = ContactMessage
        fields = ["id", "name", "email", "subject", "message"]
        extra_kwargs = {"message": {"min_length": 10, "max_length": 2000}}
