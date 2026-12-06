from rest_framework.permissions import AllowAny
from rest_framework import viewsets
from common.views import ManagedViewSet
from .models import DeliveryZone
from .serializers import ZoneSerializer


class PublicZoneViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = ZoneSerializer
    queryset = DeliveryZone.objects.filter(active=True)


class AdminZoneViewSet(ManagedViewSet):
    serializer_class = ZoneSerializer
    queryset = DeliveryZone.objects.all()
