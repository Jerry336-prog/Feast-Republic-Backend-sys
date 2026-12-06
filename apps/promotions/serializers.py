from rest_framework import serializers
from common.serializers import ModelSerializer, Money
from .models import Promotion


class PromotionSerializer(ModelSerializer):
    value = Money(min_value=0)
    minimum = Money(min_value=0)
    maxDiscount = Money(
        source="max_discount", allow_null=True, required=False, min_value=0
    )
    used = serializers.SerializerMethodField()

    class Meta:
        model = Promotion
        fields = [
            "id",
            "name",
            "code",
            "type",
            "value",
            "minimum",
            "maxDiscount",
            "start",
            "end",
            "limit",
            "used",
            "active",
            "description",
        ]

    def get_used(self, obj) -> int:
        return obj.redemptions.count()

    def validate_code(self, value):
        return value.strip().upper()

    def validate(self, data):
        get = lambda name, default=None: data.get(
            name, getattr(self.instance, name, default)
        )
        if (
            get("end") < get("start")
            or get("type") == "percentage"
            and get("value", 0) > 100
            or get("value", 0) <= 0
        ):
            raise serializers.ValidationError(
                "Check promotion dates and discount value."
            )
        return data
