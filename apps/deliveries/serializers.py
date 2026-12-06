from common.serializers import ModelSerializer, Money
from .models import DeliveryZone


class ZoneSerializer(ModelSerializer):
    fee = Money(min_value=0)

    class Meta:
        model = DeliveryZone
        fields = ["id", "name", "fee", "active"]
