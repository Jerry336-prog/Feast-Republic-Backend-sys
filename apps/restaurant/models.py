from datetime import time
from django.conf import settings
from django.db import models
from common.models import Record


class RestaurantSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    name = models.CharField(max_length=100, default="Feast Republic")
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=24, blank=True)
    address = models.CharField(max_length=500, blank=True)
    description = models.TextField(default="Where Flavour Belongs.")
    opening_time = models.TimeField(default=time(9, 0))
    closing_time = models.TimeField(default=time(21, 0))
    ordering_enabled = models.BooleanField(default=True)


class AuditLog(Record):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True
    )
    action = models.CharField(max_length=160)
    resource = models.CharField(max_length=80)
    resource_id = models.CharField(max_length=100, blank=True)


class ContactMessage(Record):
    name = models.CharField(max_length=150)
    email = models.EmailField()
    subject = models.CharField(max_length=120)
    message = models.TextField()
