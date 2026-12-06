from django.utils import timezone
from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from rest_framework.response import Response
from common.views import ManagedViewSet
from .models import Promotion
from .serializers import PromotionSerializer


class PublicPromotionViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = PromotionSerializer

    def get_queryset(self):
        today = timezone.localdate()
        return Promotion.objects.filter(active=True, start__lte=today, end__gte=today)


class AdminPromotionViewSet(ManagedViewSet):
    serializer_class = PromotionSerializer
    queryset = Promotion.objects.all()


class ValidatePromotionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        from apps.orders.services import validate_checkout

        result = validate_checkout(request.data)
        return Response({"discount": result["discount"], "total": result["total"]})
