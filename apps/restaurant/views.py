from django.conf import settings
from django.db import connection
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import viewsets
from rest_framework.throttling import ScopedRateThrottle
from common.permissions import IsRestaurantAdmin
from apps.notifications.services import queue_email
from .models import RestaurantSettings, AuditLog
from .serializers import SettingsSerializer, AuditSerializer, ContactSerializer


class SettingsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        settings, _ = RestaurantSettings.objects.get_or_create(pk=1)
        return Response(SettingsSerializer(settings).data)


class AdminSettingsView(APIView):
    permission_classes = [IsRestaurantAdmin]

    def get(self, request):
        settings, _ = RestaurantSettings.objects.get_or_create(pk=1)
        return Response(SettingsSerializer(settings).data)

    def patch(self, request):
        record, _ = RestaurantSettings.objects.get_or_create(pk=1)
        serializer = SettingsSerializer(record, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        AuditLog.objects.create(
            actor=request.user,
            action="Updated restaurant configuration",
            resource="restaurant.settings",
            resource_id="1",
        )
        return Response(serializer.data)


class ContactView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "contact"

    def post(self, request):
        serializer = ContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = serializer.save()
        queue_email(
            settings.CONTACT_EMAIL,
            "Feast Republic enquiry",
            f"From: {message.name} <{message.email}>\nSubject: {message.subject}\n\n{message.message}",
        )
        return Response({"detail": "Your message has been received."}, status=201)


class AuditViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsRestaurantAdmin]
    serializer_class = AuditSerializer
    queryset = AuditLog.objects.select_related("actor").all()


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return Response({"status": "ok", "service": "feast-republic-api"})
