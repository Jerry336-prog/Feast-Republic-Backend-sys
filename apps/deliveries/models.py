from django.db import models
from django.db.models import Q
from common.models import Record


class DeliveryZone(Record):
    name = models.CharField(max_length=120, unique=True)
    fee = models.DecimalField(max_digits=10, decimal_places=2)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(fee__gte=0), name="delivery_fee_nonnegative"
            )
        ]


class Delivery(Record):
    order = models.OneToOneField(
        "orders.Order", on_delete=models.PROTECT, related_name="delivery"
    )
    assignee = models.CharField(max_length=150, blank=True)
    dispatch_notes = models.TextField(blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
