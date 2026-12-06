from django.conf import settings
from django.db import models
from django.db.models import Q
from common.models import Record


class Promotion(Record):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=40, unique=True)
    type = models.CharField(
        max_length=12, choices=[("percentage", "Percentage"), ("fixed", "Fixed")]
    )
    value = models.DecimalField(max_digits=10, decimal_places=2)
    minimum = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    start = models.DateField()
    end = models.DateField()
    limit = models.PositiveIntegerField(default=100)
    active = models.BooleanField(default=True)
    description = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(value__gt=0), name="promotion_positive"),
            models.CheckConstraint(
                condition=Q(end__gte=models.F("start")), name="promotion_dates_valid"
            ),
        ]


class PromotionRedemption(Record):
    promotion = models.ForeignKey(
        Promotion, on_delete=models.PROTECT, related_name="redemptions"
    )
    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
