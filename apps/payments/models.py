import secrets
from django.db import models
from common.models import Record


def payment_reference():
    return f"FR-{secrets.token_hex(16)}"


class Payment(Record):
    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT, related_name="payments"
    )
    reference = models.CharField(max_length=80, default=payment_reference, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="NGN")
    status = models.CharField(max_length=20, default="PENDING", db_index=True)
    authorization_url = models.URLField(max_length=1000, blank=True)
    provider_id = models.CharField(max_length=80, blank=True, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    channel = models.CharField(max_length=40, blank=True)


class Refund(Record):
    payment = models.OneToOneField(
        Payment, on_delete=models.PROTECT, related_name="refund"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=20, default="REFUND_PENDING")
    provider_id = models.CharField(max_length=80, blank=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)


class WebhookEvent(Record):
    event_key = models.CharField(max_length=64, unique=True)
    event_type = models.CharField(max_length=80)
    payload = models.JSONField()
    processed = models.BooleanField(default=False)
    attempts = models.PositiveIntegerField(default=0)
