import hashlib, json
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import serializers
from rest_framework.generics import get_object_or_404
from common.permissions import IsRestaurantAdmin
from apps.orders.models import Order
from apps.orders.serializers import OrderSerializer
from apps.orders.services import authorize_order
from .models import Payment, Refund, WebhookEvent
from .services import (
    initialize,
    verify,
    valid_webhook,
    process_event,
    request_refund,
    submit_refund,
)


class InitializeView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        order = get_object_or_404(Order, pk=request.data.get("order_id"))
        authorize_order(request, order)
        payment = initialize(order.pk)
        return Response(
            {
                "reference": payment.reference,
                "authorization_url": payment.authorization_url,
            }
        )


class VerifyView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        reference = str(request.data.get("reference", ""))
        if len(reference) > 80:
            raise serializers.ValidationError("Invalid payment reference.")
        payment = get_object_or_404(
            Payment.objects.select_related("order"), reference=reference
        )
        authorize_order(request, payment.order)
        payment, order = verify(reference)
        return Response(
            {
                "paymentStatus": order.payment_status,
                "attemptStatus": payment.status,
                "order": OrderSerializer(order).data,
            }
        )


class WebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def post(self, request):
        raw = request.body
        if not valid_webhook(raw, request.headers):
            return Response({"detail": "Invalid webhook signature."}, status=401)
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError):
            return Response({"detail": "Invalid event."}, status=400)
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            return Response(status=400)
        event_type = str(payload.get("event", ""))
        data = payload["data"]
        key = hashlib.sha256(
            f"{event_type}:{data.get('id', data.get('reference', ''))}:{data.get('status', '')}".encode()
        ).hexdigest()
        event, _ = WebhookEvent.objects.get_or_create(
            event_key=key, defaults={"event_type": event_type, "payload": payload}
        )
        if not event.processed:
            process_event(event)
        return Response({"received": True})


class RefundView(APIView):
    permission_classes = [IsRestaurantAdmin]

    def post(self, request):
        order = get_object_or_404(Order, pk=request.data.get("order_id"))
        refund = request_refund(
            order.pk,
            str(request.data.get("reason", "Administrator refund review"))[:500],
            payment_id=request.data.get("payment_id"),
        )
        return Response({"id": str(refund.pk), "status": refund.status})


class SubmitRefundView(APIView):
    permission_classes = [IsRestaurantAdmin]

    def post(self, request, pk):
        refund = get_object_or_404(Refund.objects.select_related("payment"), pk=pk)
        if request.data.get("confirm") is not True:
            raise serializers.ValidationError(
                "Explicit refund confirmation is required."
            )
        refund = submit_refund(refund)
        from apps.restaurant.models import AuditLog

        AuditLog.objects.create(
            actor=request.user,
            action="Submitted refund to gateway",
            resource="payments.refund",
            resource_id=str(refund.pk),
        )
        return Response(
            {
                "id": str(refund.pk),
                "status": refund.status,
                "providerId": refund.provider_id,
            }
        )


class TransactionsView(APIView):
    permission_classes = [IsRestaurantAdmin]

    def get(self, request, pk=None):
        payments = Payment.objects.select_related("order").all()
        if pk:
            payments = payments.filter(pk=pk)
        results = [
            {
                "id": str(payment.pk),
                "reference": payment.reference,
                "orderId": str(payment.order_id),
                "orderNumber": payment.order.number,
                "amount": payment.amount,
                "currency": payment.currency,
                "status": payment.status,
                "method": payment.channel or "online",
                "created": payment.created_at,
                "verifiedAt": payment.verified_at,
                "refundId": str(payment.refund.pk)
                if hasattr(payment, "refund")
                else None,
                "refundStatus": payment.refund.status
                if hasattr(payment, "refund")
                else None,
            }
            for payment in payments
        ]
        if pk and not results:
            return Response(status=404)
        return Response(results[0] if pk else results)
