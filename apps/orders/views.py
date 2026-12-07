from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.http import FileResponse
from rest_framework import viewsets, serializers
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.throttling import ScopedRateThrottle
from common.permissions import IsOperator, has_permission
from apps.deliveries.models import Delivery
from .models import Order
from .serializers import OrderSerializer, CheckoutSerializer, ActiveOrderSerializer
from .services import (
    validate_checkout,
    create_order,
    authorize_order,
    transition_order,
    owner_session,
)


class CheckoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        checked = validate_checkout(serializer.validated_data)
        return Response(
            {
                "subtotal": checked["subtotal"],
                "deliveryFee": checked["zone"].fee,
                "discount": checked["discount"],
                "total": checked["total"],
            }
        )


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrderSerializer

    def get_permissions(self):
        return (
            [AllowAny()]
            if self.action in ["create", "retrieve", "active"]
            else super().get_permissions()
        )

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .prefetch_related("items", "history")
            .select_related("delivery")
            if self.request.user.is_authenticated
            else Order.objects.none()
        )

    @action(detail=False, methods=["get"], serializer_class=ActiveOrderSerializer)
    def active(self, request):
        ownership = Q(pk__in=[])
        if request.user.is_authenticated:
            ownership |= Q(user=request.user)
        # A read must not create a new guest session or expose another customer's orders.
        if request.session.session_key:
            ownership |= Q(user__isnull=True, owner_session=owner_session(request))
        orders = (
            Order.objects.filter(ownership)
            .order_by("-created_at", "-pk")
            .exclude(status__in=["DELIVERED", "CANCELLED", "REJECTED"])
            .exclude(status="AWAITING_PAYMENT", expires_at__lte=timezone.now())
        )
        page = self.paginate_queryset(orders)
        response = self.get_paginated_response(
            ActiveOrderSerializer(page, many=True).data
        )
        response["Cache-Control"] = "private, no-store"
        return response

    def retrieve(self, request, *args, **kwargs):
        order = get_object_or_404(Order, pk=kwargs["pk"])
        authorize_order(request, order)
        return Response(OrderSerializer(order).data)

    def create(self, request):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data.get("idempotencyKey"):
            raise serializers.ValidationError("A checkout idempotency key is required.")
        order, created = create_order(request, serializer.validated_data)
        return Response(OrderSerializer(order).data, status=201 if created else 200)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with transaction.atomic():
            order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
            authorize_order(request, order)
            if order.status not in ["AWAITING_PAYMENT", "PENDING", "CONFIRMED"]:
                raise serializers.ValidationError(
                    "Orders already being prepared cannot be cancelled directly."
                )
            # Customer cancellation has the same refund safeguards as operator cancellation.
            if order.payment_status == "PAID":
                from apps.payments.models import Refund

                payment = order.payments.filter(status="PAID").first()
                if payment:
                    Refund.objects.get_or_create(
                        payment=payment,
                        defaults={
                            "amount": payment.amount,
                            "reason": "Customer cancellation",
                        },
                    )
                order.payment_status = "REFUND_PENDING"
            order.status = "CANCELLED"
            order.save()
            order.history.create(status="CANCELLED", actor=request.user)
        return Response(OrderSerializer(order).data)


class AdminOrderViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsOperator]
    operation_permission = "orders"
    serializer_class = OrderSerializer
    queryset = Order.objects.select_related("delivery", "user").prefetch_related(
        "items", "history"
    )

    def get_permissions(self):
        if self.action in ["list", "retrieve", "partial_update", "status"]:

            class AnyOrderOperation(IsOperator):
                def has_permission(self, request, view):
                    return any(
                        has_permission(request.user, key)
                        for key in ["orders", "kitchen", "deliveries"]
                    )

            return [AnyOrderOperation()]
        return super().get_permissions()

    @action(detail=True, methods=["patch"])
    def status(self, request, pk=None):
        order = transition_order(pk, str(request.data.get("status", "")), request.user)
        return Response(OrderSerializer(order).data)

    def partial_update(self, request, pk=None):
        if not has_permission(request.user, "deliveries"):
            raise PermissionDenied()
        order = get_object_or_404(Order, pk=pk)
        data = serializers.DictField(
            child=serializers.CharField(max_length=500)
        ).run_validation(
            {
                key: request.data[key]
                for key in ["assignee", "dispatchNotes"]
                if key in request.data
            }
        )
        delivery, _ = Delivery.objects.get_or_create(order=order)
        delivery.assignee = data.get("assignee", delivery.assignee)[:150]
        delivery.dispatch_notes = data.get("dispatchNotes", delivery.dispatch_notes)
        delivery.save()
        return Response(OrderSerializer(order).data)


class TrackingView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "tracking"

    def get(self, request, token):
        order = get_object_or_404(
            Order.objects.prefetch_related("items", "history"), token=token
        )
        data = OrderSerializer(order).data
        for key in [
            "name",
            "email",
            "phone",
            "address",
            "zone",
            "instructions",
            "customerId",
            "dispatchNotes",
            "assignee",
        ]:
            data.pop(key, None)
        for item in data["items"]:
            item.pop("notes", None)
        for entry in data["history"]:
            entry.pop("actor", None)
        return Response(data)


class ReceiptView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        from apps.reports.services import receipt_pdf

        order = get_object_or_404(Order, pk=pk)
        authorize_order(request, order)
        if order.payment_status != "PAID":
            raise serializers.ValidationError(
                "Receipts are available only for verified payments."
            )
        return FileResponse(
            receipt_pdf(order),
            as_attachment=True,
            filename=f"{order.number}.pdf",
            content_type="application/pdf",
        )
