from django.conf import settings
from django.db import models
from common.models import Record


class Profile(Record):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=24, blank=True)
    role = models.CharField(
        max_length=12,
        choices=[
            ("customer", "Customer"),
            ("staff", "Staff"),
            ("admin", "Administrator"),
        ],
        default="customer",
    )
    permissions = models.JSONField(default=list, blank=True)


class Address(Record):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="addresses"
    )
    label = models.CharField(max_length=80)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=24)
    address = models.CharField(max_length=500)
    zone = models.ForeignKey("deliveries.DeliveryZone", on_delete=models.PROTECT)
