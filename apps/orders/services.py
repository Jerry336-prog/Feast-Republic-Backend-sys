import hashlib, json, secrets
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.generics import get_object_or_404
from apps.menu.services import price_lines
from apps.deliveries.models import DeliveryZone, Delivery
from apps.promotions.models import Promotion
from apps.restaurant.models import RestaurantSettings, AuditLog
from apps.notifications.models import Notification
from apps.notifications.services import queue_email
from .models import Order, OrderItem, OrderItemOption, OrderStatusHistory

TRANSITIONS = {
    "AWAITING_PAYMENT": ["CANCELLED"],
    "PENDING": ["CONFIRMED", "REJECTED", "CANCELLED"],
    "CONFIRMED": ["PREPARING", "CANCELLED"],
    "PREPARING": ["READY"],
    "READY": ["OUT_FOR_DELIVERY"],
    "OUT_FOR_DELIVERY": ["DELIVERED"],
    "DELIVERED": [],
    "REJECTED": [],
    "CANCELLED": [],
}


def owner_session(request):
    if not request.session.session_key:
        request.session.create()
    return hashlib.sha256(
        (request.session.session_key + settings.SECRET_KEY).encode()
    ).hexdigest()


def owns_order(request, order):
    return (request.user.is_authenticated and order.user_id == request.user.pk) or (
        not order.user_id and order.owner_session == owner_session(request)
    )


def authorize_order(request, order):
    from common.permissions import role

    if role(request.user) == "admin" or owns_order(request, order):
        return
    raise PermissionDenied("This order is not available to your account or session.")


def restaurant_available():
    restaurant, _ = RestaurantSettings.objects.get_or_create(pk=1)
    now = timezone.localtime().time()
    if not restaurant.ordering_enabled:
        raise ValidationError("Online ordering is currently paused.")
    if not restaurant.opening_time <= now < restaurant.closing_time:
        raise ValidationError(
            "The kitchen is currently closed. Please order during opening hours."
        )
    return restaurant


def promotion_discount(code, subtotal, lock=True):
    if not code:
        return None, Decimal("0")
    query = Promotion.objects.select_for_update() if lock else Promotion.objects
    try:
        promotion = query.get(code=code.strip().upper(), active=True)
    except Promotion.DoesNotExist:
        raise ValidationError("That promotional code is invalid.")
    today = timezone.localdate()
    # Reserve promotion capacity for unpaid, unexpired orders to avoid oversubscription.
    redeemed = promotion.redemptions.count()
    reservations = promotion.order_set.filter(
        status="AWAITING_PAYMENT", expires_at__gt=timezone.now()
    ).count()
    if (
        not promotion.start <= today <= promotion.end
        or subtotal < promotion.minimum
        or redeemed + reservations >= promotion.limit
    ):
        raise ValidationError(
            "This promotional code has expired, reached its limit, or does not apply to this bag."
        )
    discount = (
        subtotal * promotion.value / 100
        if promotion.type == "percentage"
        else promotion.value
    )
    if promotion.max_discount is not None:
        discount = min(discount, promotion.max_discount)
    return promotion, min(subtotal, discount).quantize(
        Decimal(".01"), rounding=ROUND_HALF_UP
    )


@transaction.atomic
def validate_checkout(data):
    restaurant_available()
    lines = price_lines(data.get("items", []))
    try:
        zone = DeliveryZone.objects.select_for_update().get(
            pk=data.get("zoneId"), active=True
        )
    except (DeliveryZone.DoesNotExist, ValueError, TypeError):
        raise ValidationError("Choose a supported delivery zone.")
    subtotal = sum((line["price"] * line["quantity"] for line in lines), Decimal("0"))
    promotion, discount = promotion_discount(data.get("promotionCode", ""), subtotal)
    return {
        "lines": lines,
        "zone": zone,
        "subtotal": subtotal,
        "promotion": promotion,
        "discount": discount,
        "total": subtotal - discount + zone.fee,
    }


@transaction.atomic
def create_order(request, data):
    key = data["idempotencyKey"]
    fingerprint = hashlib.sha256(
        json.dumps(
            {
                key: value
                for key, value in data.items()
                if key
                not in {
                    "idempotencyKey",
                    "total",
                    "subtotal",
                    "discount",
                    "deliveryFee",
                }
            },
            sort_keys=True,
            default=str,
        ).encode()
    ).hexdigest()
    existing = Order.objects.filter(idempotency_key=key).first()
    if existing:
        authorize_order(request, existing)
        if existing.fingerprint != fingerprint:
            raise ValidationError(
                "This checkout key was already used for a different bag. Start a new checkout."
            )
        return existing, False
    checked = validate_checkout(data)
    order = Order.objects.create(
        idempotency_key=key,
        fingerprint=fingerprint,
        number=f"FR-{timezone.localdate():%y%m%d}-{secrets.token_hex(4).upper()}",
        user=request.user if request.user.is_authenticated else None,
        owner_session=owner_session(request),
        name=data["name"],
        email=data["email"],
        phone=data["phone"],
        address=data["address"],
        zone=checked["zone"],
        zone_name=checked["zone"].name,
        instructions=data.get("instructions", ""),
        subtotal=checked["subtotal"],
        delivery_fee=checked["zone"].fee,
        discount=checked["discount"],
        total=checked["total"],
        promotion=checked["promotion"],
        expires_at=timezone.now() + timedelta(minutes=30),
    )
    for line in checked["lines"]:
        item = OrderItem.objects.create(
            order=order,
            meal=line["meal"],
            name=line["meal"].name,
            price=line["price"],
            quantity=line["quantity"],
            notes=line["notes"],
            options_label=line["options_label"],
            selections=line["selections"],
        )
        OrderItemOption.objects.bulk_create(
            [
                OrderItemOption(
                    item=item,
                    option=option,
                    group_name=option.group.name,
                    name=option.name,
                    price=option.price,
                )
                for option in line["options"]
            ]
        )
    OrderStatusHistory.objects.create(
        order=order,
        status="AWAITING_PAYMENT",
        actor=request.user if request.user.is_authenticated else None,
    )
    Delivery.objects.create(order=order)
    return order, True


@transaction.atomic
def transition_order(order_id, status, actor):
    from common.permissions import has_permission

    order = get_object_or_404(Order.objects.select_for_update(), pk=order_id)
    required = (
        "kitchen"
        if status in ["PREPARING", "READY"]
        else "deliveries"
        if status in ["OUT_FOR_DELIVERY", "DELIVERED"]
        else "orders"
    )
    if not has_permission(actor, required):
        raise PermissionDenied("You do not have permission for this order action.")
    if status not in TRANSITIONS.get(order.status, []):
        raise ValidationError("This order status transition is not allowed.")
    if status not in ["CANCELLED", "REJECTED"] and order.payment_status != "PAID":
        raise ValidationError("Only verified paid orders can enter fulfilment.")
    if status in ["CANCELLED", "REJECTED"] and order.payment_status == "PAID":
        from apps.payments.models import Refund

        payment = order.payments.filter(status="PAID").first()
        if payment:
            Refund.objects.get_or_create(
                payment=payment,
                defaults={
                    "amount": payment.amount,
                    "reason": f"Order {status.lower()}",
                },
            )
        order.payment_status = "REFUND_PENDING"
    order.status = status
    order.save(update_fields=["status", "payment_status", "updated_at"])
    OrderStatusHistory.objects.create(order=order, status=status, actor=actor)
    if status == "OUT_FOR_DELIVERY":
        Delivery.objects.filter(order=order).update(dispatched_at=timezone.now())
    if status == "DELIVERED":
        Delivery.objects.filter(order=order).update(completed_at=timezone.now())
    Notification.objects.create(
        user=order.user,
        order=order,
        title=f"Order {order.number}: {status.lower().replace('_', ' ')}",
        message="Your order status has been updated.",
    )
    AuditLog.objects.create(
        actor=actor,
        action=f"Order status: {status}",
        resource="orders.order",
        resource_id=str(order.pk),
    )
    queue_email(
        order.email,
        f"Your feast {order.number}: {status.lower().replace('_', ' ')}",
        f"Your order status is now {status}.\nTrack your feast: {settings.FRONTEND_URL}/track-order/{order.token}",
    )
    return order
