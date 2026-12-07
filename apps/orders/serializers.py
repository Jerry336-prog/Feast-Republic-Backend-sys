from rest_framework import serializers
from common.serializers import ModelSerializer, Money
from common.validators import phone_number
from .models import Order, OrderItem, OrderStatusHistory


class CheckoutSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=24)
    address = serializers.CharField(max_length=500, min_length=5)
    zoneId = serializers.UUIDField()
    instructions = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    promotionCode = serializers.CharField(
        max_length=40, required=False, allow_blank=True, default=""
    )
    items = serializers.ListField(
        child=serializers.DictField(), min_length=1, max_length=50
    )
    idempotencyKey = serializers.UUIDField(required=False)

    def validate_phone(self, value):
        return phone_number(value)


class OrderItemSerializer(ModelSerializer):
    menuId = serializers.CharField(source="meal_id")
    optionsLabel = serializers.CharField(source="options_label")

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "menuId",
            "name",
            "quantity",
            "price",
            "notes",
            "optionsLabel",
            "selections",
        ]


class HistorySerializer(ModelSerializer):
    at = serializers.DateTimeField(source="created_at")
    actor = serializers.CharField(source="actor_id", allow_null=True)

    class Meta:
        model = OrderStatusHistory
        fields = ["status", "at", "actor"]


class OrderSerializer(ModelSerializer):
    customerId = serializers.CharField(source="user_id", allow_null=True)
    deliveryFee = Money(source="delivery_fee")
    paymentStatus = serializers.CharField(source="payment_status")
    zone = serializers.CharField(source="zone_name")
    created = serializers.DateTimeField(source="created_at")
    items = OrderItemSerializer(many=True)
    history = HistorySerializer(many=True)
    assignee = serializers.CharField(source="delivery.assignee", default="")
    dispatchNotes = serializers.CharField(source="delivery.dispatch_notes", default="")

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "token",
            "customerId",
            "name",
            "email",
            "phone",
            "address",
            "zone",
            "instructions",
            "subtotal",
            "deliveryFee",
            "discount",
            "total",
            "status",
            "paymentStatus",
            "created",
            "items",
            "history",
            "assignee",
            "dispatchNotes",
        ]


class ActiveOrderSerializer(ModelSerializer):
    created = serializers.DateTimeField(source="created_at")
    paymentStatus = serializers.CharField(source="payment_status")

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "token",
            "status",
            "paymentStatus",
            "created",
            "total",
        ]
