from django.db import transaction
from rest_framework import viewsets
from common.permissions import IsRestaurantAdmin
from apps.restaurant.models import AuditLog


class ManagedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsRestaurantAdmin]

    def audit(self, action, instance):
        AuditLog.objects.create(
            actor=self.request.user,
            action=action,
            resource=instance._meta.label_lower,
            resource_id=str(instance.pk),
        )

    @transaction.atomic
    def perform_create(self, serializer):
        instance = serializer.save()
        self.audit("Created", instance)

    @transaction.atomic
    def perform_update(self, serializer):
        instance = serializer.save()
        self.audit("Updated", instance)

    @transaction.atomic
    def perform_destroy(self, instance):
        self.audit("Deleted", instance)
        instance.delete()
