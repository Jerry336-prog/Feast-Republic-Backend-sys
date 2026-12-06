import secrets
from django.conf import settings
from django.db import models
from common.models import Record


def tracking_token():
    return secrets.token_urlsafe(36)


class Order(Record):
    class Status(models.TextChoices):
        AWAITING_PAYMENT = "AWAITING_PAYMENT"
        PENDING = "PENDING"
        CONFIRMED = "CONFIRMED"
        PREPARING = "PREPARING"
        READY = "READY"
        OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
        DELIVERED = "DELIVERED"
        REJECTED = "REJECTED"
        CANCELLED = "CANCELLED"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="food_orders",
    )
    number = models.CharField(max_length=40, unique=True)
    token = models.CharField(max_length=100, default=tracking_token, unique=True)
    idempotency_key = models.UUIDField(unique=True)
    owner_session = models.CharField(max_length=64, blank=True)
    fingerprint = models.CharField(max_length=64)
    name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=24)
    address = models.CharField(max_length=500)
    zone_name = models.CharField(max_length=120)
    zone = models.ForeignKey("deliveries.DeliveryZone", on_delete=models.PROTECT)
    instructions = models.CharField(max_length=500, blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.AWAITING_PAYMENT,
        db_index=True,
    )
    payment_status = models.CharField(
        max_length=20,
        default="PENDING",
        db_index=True,
        choices=[
            (value, value)
            for value in ["PENDING", "PAID", "FAILED", "REFUND_PENDING", "REFUNDED"]
        ],
    )
    promotion = models.ForeignKey(
        "promotions.Promotion", on_delete=models.PROTECT, null=True, blank=True
    )
    expires_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["status", "payment_status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total__gte=0), name="order_total_nonnegative"
            )
        ]


class OrderItem(Record):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    meal = models.ForeignKey("menu.MenuItem", on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    quantity = models.PositiveSmallIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    notes = models.CharField(max_length=250, blank=True)
    options_label = models.TextField(blank=True)
    selections = models.JSONField(default=dict)


class OrderItemOption(Record):
    item = models.ForeignKey(
        OrderItem, on_delete=models.CASCADE, related_name="options"
    )
    option = models.ForeignKey("menu.MenuOption", on_delete=models.SET_NULL, null=True)
    group_name = models.CharField(max_length=100)
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)


class OrderStatusHistory(Record):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="history")
    status = models.CharField(max_length=24)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["created_at"]
