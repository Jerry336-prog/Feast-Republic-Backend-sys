from django.db.models import Q
from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied
from common.serializers import ModelSerializer
from common.permissions import role
from .models import Notification


class NotificationSerializer(ModelSerializer):
    created = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "title", "message", "read", "created"]
        read_only_fields = ["id", "title", "message", "created"]


class NotificationsViewSet(viewsets.ModelViewSet):
    serializer_class = NotificationSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        if self.basename == "admin-notifications" and role(self.request.user) not in [
            "admin",
            "staff",
        ]:
            raise PermissionDenied("Restaurant access is required.")
        if role(self.request.user) in ["admin", "staff"]:
            return Notification.objects.filter(Q(user=None) | Q(user=self.request.user))
        return Notification.objects.filter(user=self.request.user)
