import hashlib, hmac, re, time
from decimal import Decimal
from urllib.parse import urlparse
import httpx
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError, APIException
from apps.orders.models import Order, OrderStatusHistory
from apps.notifications.models import Notification
from apps.notifications.services import queue_email
from apps.promotions.models import Promotion, PromotionRedemption
from .models import Payment, Refund


class GatewayUnavailable(APIException):
    status_code = 502
    default_detail = (
        "The payment provider could not complete this request. Please try again."
    )


def paystack(path, method="GET", payload=None):
    key = settings.PAYSTACK_SECRET_KEY
    if not key:
        raise ValidationError("Paystack has not been configured.")
    if key.startswith("sk_live_") and not settings.PAYSTACK_ALLOW_LIVE:
        raise ValidationError(
            "Live payments are disabled. Configure Paystack test credentials."
        )
    try:
        response = httpx.request(
            method,
            "https://api.paystack.co/" + path,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=20,
        )
        body = response.json()
    except (httpx.HTTPError, ValueError):
        raise GatewayUnavailable()
    if response.status_code >= 400 or not body.get("status"):
        raise GatewayUnavailable()
    return body.get("data", {})


def kobo(amount):
    return int((Decimal(amount) * 100).quantize(Decimal("1")))


@transaction.atomic
def apply_verified(reference, data):
    payment = (
        Payment.objects.select_for_update()
        .select_related("order")
        .get(reference=reference)
    )
    order = Order.objects.select_for_update().get(pk=payment.order_id)
    if (
        data.get("reference") != payment.reference
        or data.get("currency") != "NGN"
        or data.get("amount") != kobo(payment.amount)
    ):
        raise ValidationError(
            "Payment reference, amount or currency did not match the order."
        )
    if data.get("status") != "success":
        if payment.status != "PAID":
            payment.status = (
                "FAILED"
                if data.get("status") in ["failed", "abandoned", "reversed"]
                else "PENDING"
            )
            payment.save(update_fields=["status", "updated_at"])
        return payment, order
    if payment.status == "PAID":
        return payment, order
    payment.status = "PAID"
    payment.verified_at = timezone.now()
    payment.provider_id = str(data.get("id", ""))
    payment.channel = str(data.get("channel", ""))[:40]
    payment.save()
    # A second paid attempt must never fulfil an order twice; retain it for refund review.
    duplicate = order.payments.filter(status="PAID").exclude(pk=payment.pk).exists()
    if duplicate:
        Refund.objects.get_or_create(
            payment=payment,
            defaults={
                "amount": payment.amount,
                "reason": "Duplicate payment for already-paid order",
            },
        )
        return payment, order
    order.payment_status = "PAID"
    refund_required = order.status in ["REJECTED", "CANCELLED"]
    if order.promotion_id:
        promo = Promotion.objects.select_for_update().get(pk=order.promotion_id)
        if (
            promo.redemptions.count() >= promo.limit
            and not promo.redemptions.filter(order=order).exists()
        ):
            refund_required = True
        if not refund_required:
            PromotionRedemption.objects.get_or_create(
                order=order,
                defaults={
                    "promotion": promo,
                    "user": order.user,
                    "amount": order.discount,
                },
            )
    if refund_required:
        order.status = "CANCELLED"
        order.payment_status = "REFUND_PENDING"
        Refund.objects.get_or_create(
            payment=payment,
            defaults={
                "amount": payment.amount,
                "reason": "Paid after cancellation or promotion reservation expiry",
            },
        )
    else:
        order.status = "PENDING"
    order.save(update_fields=["status", "payment_status", "updated_at"])
    OrderStatusHistory.objects.create(order=order, status=order.status)
    Notification.objects.create(
        order=order,
        title=f"New paid order {order.number}",
        message="Review this order before preparation."
        if not refund_required
        else "This paid order needs refund review.",
    )
    queue_email(
        order.email,
        f"Your Feast Republic order {order.number}",
        f"Payment received for {order.number}. Status: {order.status}.\nTotal: NGN {order.total}\nTrack: {settings.FRONTEND_URL}/track-order/{order.token}",
    )
    return payment, order


def verify(reference):
    data = paystack("transaction/verify/" + reference)
    return apply_verified(reference, data)


@transaction.atomic
def initialize(order_id):
    order = Order.objects.select_for_update().get(pk=order_id)
    if (
        order.payment_status in ["PAID", "REFUND_PENDING", "REFUNDED"]
        or order.status != "AWAITING_PAYMENT"
    ):
        raise ValidationError("This order is not awaiting payment.")
    if order.expires_at <= timezone.now():
        raise ValidationError(
            "This checkout has expired. Please return to your bag and begin a new checkout."
        )
    existing = order.payments.filter(status="PENDING").first()
    if existing and existing.authorization_url:
        return existing
    payment = Payment.objects.create(order=order, amount=order.total)
    result = paystack(
        "transaction/initialize",
        "POST",
        {
            "email": order.email,
            "amount": kobo(order.total),
            "currency": "NGN",
            "reference": payment.reference,
            "callback_url": f"{settings.FRONTEND_URL}/payment/processing",
            "metadata": {"order_id": str(order.pk)},
        },
    )
    url = result.get("authorization_url", "")
    parsed = urlparse(url)
    if parsed.scheme != "https" or not (
        parsed.hostname == "checkout.paystack.com"
        or (parsed.hostname or "").endswith(".paystack.com")
    ):
        raise GatewayUnavailable()
    payment.authorization_url = url
    payment.save(update_fields=["authorization_url", "updated_at"])
    return payment


def valid_webhook(body, headers):
    modern = headers.get("Paystack-Signature")
    if modern:
        secret = settings.PAYSTACK_WEBHOOK_SECRET
        if not secret:
            return False
        timestamp = None
        signatures = []
        for part in modern.split(","):
            key, _, value = part.strip().partition("=")
            if key == "t":
                if timestamp is not None or not value.isdigit():
                    return False
                timestamp = int(value)
            elif key == "v1" and ":" in value:
                signatures.append(value.split(":", 1)[1])
        if timestamp is None or abs(time.time() - timestamp) > 300:
            return False
        digest = hmac.new(
            secret.encode(), str(timestamp).encode() + b"." + body, hashlib.sha512
        ).hexdigest()
        return any(
            re.fullmatch(r"[0-9a-f]{128}", value) and hmac.compare_digest(digest, value)
            for value in signatures
        )
    legacy = headers.get("X-Paystack-Signature", "")
    return bool(
        settings.PAYSTACK_SECRET_KEY
        and re.fullmatch(r"[0-9a-f]{128}", legacy)
        and hmac.compare_digest(
            hmac.new(
                settings.PAYSTACK_SECRET_KEY.encode(), body, hashlib.sha512
            ).hexdigest(),
            legacy,
        )
    )


def process_event(event):
    payload = event.payload
    data = payload.get("data", {})
    if event.event_type == "charge.success":
        reference = data.get("reference", "")
        if Payment.objects.filter(reference=reference).exists():
            verify(reference)
    elif event.event_type in [
        "refund.processed",
        "refund.failed",
        "refund.pending",
        "refund.processing",
    ]:
        ident = str(data.get("id", ""))
        with transaction.atomic():
            refund = (
                Refund.objects.select_for_update().filter(provider_id=ident).first()
            )
            if (
                refund
                and event.event_type == "refund.processed"
                and refund.status != "REFUNDED"
            ):
                # Signed event plus server lookup prevents client-reported refunds.
                confirmed = paystack("refund/" + ident)
                if confirmed.get("status") == "processed" and int(
                    confirmed.get("amount", 0)
                ) == kobo(refund.amount):
                    refund.status = "REFUNDED"
                    refund.processed_at = timezone.now()
                    refund.save()
                    order = refund.payment.order
                    if (
                        not order.payments.filter(status="PAID")
                        .exclude(refund__status="REFUNDED")
                        .exists()
                    ):
                        order.payment_status = "REFUNDED"
                        order.save(update_fields=["payment_status", "updated_at"])
    event.processed = True
    event.attempts += 1
    event.save(update_fields=["processed", "attempts", "updated_at"])


@transaction.atomic
def request_refund(order_id, reason, payment_id=None):
    order = Order.objects.select_for_update().get(pk=order_id)
    payments = order.payments.filter(status="PAID")
    payment = (
        payments.filter(pk=payment_id).first()
        if payment_id
        else payments.order_by("created_at").first()
    )
    if not payment:
        raise ValidationError("No verified payment is available for refund.")
    refund, _ = Refund.objects.get_or_create(
        payment=payment, defaults={"amount": payment.amount, "reason": reason}
    )
    if refund.status == "REFUNDED":
        return refund
    available = (
        order.payments.filter(status="PAID")
        .exclude(pk=payment.pk)
        .exclude(
            refund__status__in=[
                "REFUND_PENDING",
                "SUBMITTING",
                "PROCESSING",
                "RECONCILE",
                "REFUNDED",
            ]
        )
    )
    if not available.exists():
        order.payment_status = "REFUND_PENDING"
        order.save(update_fields=["payment_status", "updated_at"])
    return refund


def submit_refund(refund):
    # Commit a guard before contacting the gateway: an ambiguous timeout requires
    # reconciliation instead of a second request that could return money twice.
    with transaction.atomic():
        refund = (
            Refund.objects.select_for_update()
            .select_related("payment")
            .get(pk=refund.pk)
        )
        if refund.provider_id:
            return refund
        if refund.status != "REFUND_PENDING":
            raise ValidationError(
                "This refund has already been submitted. Reconcile its provider status before retrying."
            )
        refund.status = "SUBMITTING"
        refund.save(update_fields=["status", "updated_at"])
    try:
        data = paystack(
            "refund",
            "POST",
            {
                "transaction": refund.payment.reference,
                "amount": kobo(refund.amount),
                "merchant_note": refund.reason,
            },
        )
        provider_id = str(data.get("id", ""))
        if not provider_id:
            raise GatewayUnavailable()
    except Exception:
        Refund.objects.filter(pk=refund.pk).update(status="RECONCILE")
        raise
    refund.provider_id = provider_id
    refund.status = "PROCESSING"
    refund.save(update_fields=["provider_id", "status", "updated_at"])
    return refund
