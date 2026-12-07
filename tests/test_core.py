import hashlib, hmac, json, uuid
from datetime import time
from decimal import Decimal
from unittest.mock import patch
import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIClient
from apps.accounts.models import Profile
from apps.menu.models import MenuItem, Category
from apps.deliveries.models import DeliveryZone
from apps.restaurant.models import RestaurantSettings
from apps.orders.models import Order
from apps.payments.models import Payment, Refund, WebhookEvent
from apps.payments.services import apply_verified, valid_webhook, submit_refund

pytestmark = pytest.mark.django_db
BASE = "/api/v1/"


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def catalog():
    call_command("seed_restaurant", verbosity=0)
    restaurant = RestaurantSettings.objects.get(pk=1)
    restaurant.opening_time = time(0)
    restaurant.closing_time = time(23, 59, 59)
    restaurant.save()
    return MenuItem.objects.get(name="Bottled Water")


@pytest.fixture
def admin():
    user = User.objects.create_user(
        "admin@example.com",
        email="admin@example.com",
        password="SafeRandomPass!781",
        is_superuser=True,
        is_staff=True,
    )
    Profile.objects.create(user=user, name="Administrator", role="admin")
    return user


def checkout(catalog):
    return {
        "name": "Test Customer",
        "email": "customer@example.com",
        "phone": "08012345678",
        "address": "123 Test Street",
        "zoneId": str(DeliveryZone.objects.first().pk),
        "items": [{"menuId": str(catalog.pk), "quantity": 2, "selections": {}}],
        "idempotencyKey": str(uuid.uuid4()),
        "total": 1,
    }


def order(client, catalog):
    response = client.post(BASE + "orders/", checkout(catalog), format="json")
    assert response.status_code == 201, response.data
    return Order.objects.get(pk=response.data["id"])


def verified(payment):
    return {
        "reference": payment.reference,
        "currency": "NGN",
        "amount": int(payment.amount * 100),
        "status": "success",
        "id": 234,
        "channel": "card",
    }


def test_registration_login_and_password_revocation(client):
    response = client.post(
        BASE + "auth/register/",
        {
            "name": "Customer",
            "email": "User@Example.com",
            "password": "SaferPassword!7351",
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.cookies["feast_access"]["httponly"]
    assert response.data["role"] == "customer"
    assert client.get(BASE + "auth/me/").status_code == 200
    refresh = client.cookies["feast_refresh"].value
    user = User.objects.get(username="user@example.com")
    user.set_password("DifferentSecret!913")
    user.save()
    client.cookies["feast_refresh"] = refresh
    assert client.post(BASE + "auth/refresh/", {}, format="json").status_code == 401


def test_csrf_required_for_anonymous_mutation(catalog):
    browser = APIClient(enforce_csrf_checks=True)
    assert (
        browser.post(BASE + "orders/", checkout(catalog), format="json").status_code
        == 403
    )
    assert browser.get(BASE + "auth/csrf/").status_code == 200
    token = browser.cookies["csrftoken"].value
    response = browser.post(
        BASE + "orders/", checkout(catalog), format="json", HTTP_X_CSRFTOKEN=token
    )
    assert response.status_code == 201, response.data


def test_order_authority_idempotency_and_guest_privacy(client, catalog):
    payload = checkout(catalog)
    result = client.post(BASE + "orders/", payload, format="json")
    assert result.status_code == 201, result.data
    saved = Order.objects.get(pk=result.data["id"])
    assert saved.subtotal == catalog.price * 2
    assert saved.total == saved.subtotal + saved.delivery_fee
    assert client.post(BASE + "orders/", payload, format="json").status_code == 200
    assert Order.objects.count() == 1
    stranger = APIClient()
    assert stranger.get(BASE + f"orders/{saved.pk}/").status_code in [401, 403]
    tracking = stranger.get(BASE + f"tracking/{saved.token}/")
    assert tracking.status_code == 200
    for field in ["email", "phone", "address", "name", "instructions"]:
        assert field not in tracking.data
    assert stranger.get(BASE + "tracking/unknown-token/").status_code == 404


def test_checkout_rejects_unavailable_and_invalid_zone(client, catalog):
    payload = checkout(catalog)
    payload["zoneId"] = str(uuid.uuid4())
    assert client.post(BASE + "orders/", payload, format="json").status_code == 400
    catalog.available = False
    catalog.save()
    payload = checkout(catalog)
    assert client.post(BASE + "orders/", payload, format="json").status_code == 400


def test_payments_are_verified_once_and_amount_checked(client, catalog):
    saved = order(client, catalog)
    payment = Payment.objects.create(order=saved, amount=saved.total)
    bad = verified(payment)
    bad["amount"] = 1
    from rest_framework.exceptions import ValidationError

    with pytest.raises(ValidationError):
        apply_verified(payment.reference, bad)
    apply_verified(payment.reference, verified(payment))
    apply_verified(payment.reference, verified(payment))
    saved.refresh_from_db()
    assert saved.status == "PENDING" and saved.payment_status == "PAID"
    assert saved.history.filter(status="PENDING").count() == 1
    duplicate = Payment.objects.create(order=saved, amount=saved.total)
    apply_verified(duplicate.reference, verified(duplicate))
    assert Refund.objects.filter(payment=duplicate).count() == 1


def test_webhook_signature_and_duplicate_delivery(client, catalog, settings):
    saved = order(client, catalog)
    payment = Payment.objects.create(order=saved, amount=saved.total)
    raw = json.dumps(
        {"event": "charge.success", "data": {"id": 123, "reference": payment.reference}}
    ).encode()
    signature = hmac.new(
        settings.PAYSTACK_SECRET_KEY.encode(), raw, hashlib.sha512
    ).hexdigest()
    assert not valid_webhook(raw, {"X-Paystack-Signature": "0" * 128})
    assert (
        client.post(
            BASE + "payments/webhook/", raw, content_type="application/json"
        ).status_code
        == 401
    )
    with patch(
        "apps.payments.services.paystack", return_value=verified(payment)
    ) as gateway:
        for _ in range(2):
            response = client.post(
                BASE + "payments/webhook/",
                raw,
                content_type="application/json",
                HTTP_X_PAYSTACK_SIGNATURE=signature,
            )
            assert response.status_code == 200, response.data
        assert gateway.call_count == 1
    assert WebhookEvent.objects.count() == 1


def test_admin_permissions_status_and_paid_receipt(client, catalog, admin):
    saved = order(client, catalog)
    assert client.get(BASE + "admin/menu/").status_code in [401, 403]
    client.force_authenticate(admin)
    assert (
        client.patch(
            BASE + f"admin/orders/{saved.pk}/status/",
            {"status": "CONFIRMED"},
            format="json",
        ).status_code
        == 400
    )
    payment = Payment.objects.create(order=saved, amount=saved.total)
    apply_verified(payment.reference, verified(payment))
    response = client.patch(
        BASE + f"admin/orders/{saved.pk}/status/",
        {"status": "CONFIRMED"},
        format="json",
    )
    assert response.status_code == 200, response.data
    pdf = client.get(BASE + f"receipts/{saved.pk}/")
    assert pdf.status_code == 200
    assert b"".join(pdf.streaming_content).startswith(b"%PDF")
    assert client.get(BASE + "admin/reports/export/").status_code == 200


def test_staff_cannot_change_prices(client, catalog):
    user = User.objects.create_user("staff@example.com")
    Profile.objects.create(
        user=user, name="Staff", role="staff", permissions=["availability"]
    )
    client.force_authenticate(user)
    assert (
        client.patch(
            BASE + f"admin/menu/{catalog.pk}/", {"price": 1}, format="json"
        ).status_code
        == 400
    )
    assert (
        client.patch(
            BASE + f"admin/menu/{catalog.pk}/", {"available": False}, format="json"
        ).status_code
        == 200
    )
    assert client.get(BASE + "admin/payments/").status_code == 403


def test_refund_timeout_cannot_resubmit(client, catalog):
    saved = order(client, catalog)
    payment = Payment.objects.create(order=saved, amount=saved.total, status="PAID")
    refund = Refund.objects.create(
        payment=payment, amount=payment.amount, reason="Test"
    )
    from apps.payments.services import GatewayUnavailable
    from rest_framework.exceptions import ValidationError

    with patch("apps.payments.services.paystack", side_effect=GatewayUnavailable()):
        with pytest.raises(GatewayUnavailable):
            submit_refund(refund)
    refund.refresh_from_db()
    assert refund.status == "RECONCILE"
    with patch("apps.payments.services.paystack") as gateway:
        with pytest.raises(ValidationError):
            submit_refund(refund)
        gateway.assert_not_called()


def test_seed_is_idempotent(catalog):
    count = MenuItem.objects.count()
    catalog.price = Decimal("789.00")
    catalog.save()
    call_command("seed_restaurant", verbosity=0)
    catalog.refresh_from_db()
    assert MenuItem.objects.count() == count and catalog.price == Decimal("789.00")


def test_customization_rejects_missing_and_foreign_choices(client, catalog):
    meal = MenuItem.objects.get(slug="jollof")
    payload = checkout(catalog)
    payload["items"] = [{"menuId": str(meal.pk), "quantity": 1, "selections": {}}]
    assert client.post(BASE + "orders/", payload, format="json").status_code == 400
    selections = {}
    extra = Decimal("0")
    for group in meal.option_groups.all():
        minimum = max(group.min, int(group.required))
        choices = list(group.options.filter(available=True)[:minimum])
        if choices:
            selections[str(group.pk)] = [str(item.pk) for item in choices]
            extra += sum(item.price for item in choices)
    payload["items"][0]["selections"] = selections
    result = client.post(BASE + "orders/", payload, format="json")
    assert result.status_code == 201, result.data
    assert (
        Decimal(str(result.data["subtotal"]))
        == (meal.promo_price or meal.price) + extra
    )
    selections[str(uuid.uuid4())] = [str(uuid.uuid4())]
    payload["idempotencyKey"] = str(uuid.uuid4())
    assert client.post(BASE + "orders/", payload, format="json").status_code == 400


def test_customer_address_ownership_and_cart_merge(client, catalog):
    first = User.objects.create_user("one@example.com")
    second = User.objects.create_user("two@example.com")
    client.force_authenticate(first)
    address = {
        "label": "Home",
        "name": "Test Customer",
        "phone": "08012345678",
        "address": "123 Test Street",
        "zoneId": str(DeliveryZone.objects.first().pk),
    }
    result = client.post(BASE + "addresses/", address, format="json")
    assert result.status_code == 201, result.data
    address_id = result.data["id"]
    items = checkout(catalog)["items"]
    for _ in range(2):
        result = client.post(BASE + "cart/merge/", {"items": items}, format="json")
        assert result.status_code == 200, result.data
    assert len(result.data["items"]) == 1 and result.data["items"][0]["quantity"] == 2
    client.force_authenticate(second)
    assert (
        client.patch(
            BASE + f"addresses/{address_id}/", {"label": "Stolen"}, format="json"
        ).status_code
        == 404
    )
    assert client.get(BASE + "cart/").data["items"] == []


def test_menu_crud_archives_historical_meals(client, catalog, admin):
    saved = order(client, catalog)
    client.force_authenticate(admin)
    result = client.post(
        BASE + "admin/menu/",
        {
            "name": "Test Meal",
            "slug": "test-meal",
            "description": "Test meal description",
            "categoryId": str(Category.objects.first().pk),
            "price": 1500,
            "image": "",
            "available": True,
            "published": True,
            "featured": False,
            "allergens": "",
            "optionGroupIds": [],
        },
        format="json",
    )
    assert result.status_code == 201, result.data
    assert (
        client.patch(
            BASE + f"admin/menu/{catalog.pk}/", {"price": 999}, format="json"
        ).status_code
        == 200
    )
    saved.refresh_from_db()
    assert saved.items.first().price == Decimal("400")
    assert client.delete(BASE + f"admin/menu/{catalog.pk}/").status_code == 204
    catalog.refresh_from_db()
    assert not catalog.published
    assert Order.objects.filter(pk=saved.pk).exists()


def test_promotion_reservation_limits(client, catalog):
    from apps.promotions.models import Promotion
    from datetime import timedelta
    from django.utils import timezone

    today = timezone.localdate()
    Promotion.objects.create(
        name="Test discount",
        code="LIMITED",
        type="percentage",
        value=10,
        minimum=0,
        limit=1,
        start=today - timedelta(days=1),
        end=today + timedelta(days=1),
    )
    payload = checkout(catalog)
    payload["promotionCode"] = "LIMITED"
    first = client.post(BASE + "orders/", payload, format="json")
    assert first.status_code == 201, first.data
    assert first.data["discount"] == 80
    payload["idempotencyKey"] = str(uuid.uuid4())
    assert client.post(BASE + "orders/", payload, format="json").status_code == 400


def test_failed_attempt_and_retry_initialization(client, catalog):
    saved = order(client, catalog)
    payment = Payment.objects.create(order=saved, amount=saved.total)
    data = verified(payment)
    data["status"] = "failed"
    apply_verified(payment.reference, data)
    saved.refresh_from_db()
    assert saved.status == "AWAITING_PAYMENT" and saved.payment_status == "PENDING"
    with patch(
        "apps.payments.services.paystack",
        return_value={"authorization_url": "https://checkout.paystack.com/test-only"},
    ):
        first = client.post(
            BASE + "payments/initialize/", {"order_id": str(saved.pk)}, format="json"
        )
        second = client.post(
            BASE + "payments/initialize/", {"order_id": str(saved.pk)}, format="json"
        )
    assert (
        first.status_code == 200 and second.data["reference"] == first.data["reference"]
    )
    assert Payment.objects.filter(order=saved).count() == 2


def test_rejection_creates_refund_and_reports_reconcile(client, catalog, admin):
    saved = order(client, catalog)
    payment = Payment.objects.create(order=saved, amount=saved.total)
    apply_verified(payment.reference, verified(payment))
    client.force_authenticate(admin)
    result = client.patch(
        BASE + f"admin/orders/{saved.pk}/status/", {"status": "REJECTED"}, format="json"
    )
    assert result.status_code == 200, result.data
    refund = Refund.objects.get(payment=payment)
    assert refund.status == "REFUND_PENDING"
    report = client.get(BASE + "admin/reports/sales/")
    assert Decimal(str(report.data["grossRevenue"])) == saved.total
    assert report.data["refundedValue"] == 0
    refund.status = "REFUNDED"
    refund.save()
    report = client.get(BASE + "admin/reports/sales/")
    assert report.data["netRevenue"] == 0


def test_customer_cannot_read_admin_notifications(client, catalog):
    user = User.objects.create_user("person@example.com")
    Profile.objects.create(user=user, name="Person")
    client.force_authenticate(user)
    assert client.get(BASE + "admin/notifications/").status_code == 403


def test_invalid_image_upload_rejected(client, admin):
    from django.core.files.uploadedfile import SimpleUploadedFile

    client.force_authenticate(admin)
    result = client.post(
        BASE + "admin/menu/images/",
        {
            "image": SimpleUploadedFile(
                "fake.png", b"not an image", content_type="image/png"
            )
        },
        format="multipart",
    )
    assert result.status_code == 400


def test_refund_targets_selected_payment_attempt(client, catalog):
    from apps.payments.services import request_refund

    saved = order(client, catalog)
    first = Payment.objects.create(order=saved, amount=saved.total)
    apply_verified(first.reference, verified(first))
    second = Payment.objects.create(order=saved, amount=saved.total)
    apply_verified(second.reference, verified(second))
    refund = request_refund(saved.pk, "Review original payment", payment_id=first.pk)
    assert refund.payment_id == first.pk
    saved.refresh_from_db()
    assert saved.payment_status == "REFUND_PENDING"
    assert Refund.objects.filter(payment=second).exists()


def test_duplicate_cart_lines_preserve_total_quantity(client, catalog):
    user = User.objects.create_user("cart-test@example.com")
    client.force_authenticate(user)
    line = checkout(catalog)["items"][0]
    response = client.put(BASE + "cart/", {"items": [line, line]}, format="json")
    assert response.status_code == 200, response.data
    assert (
        len(response.data["items"]) == 1 and response.data["items"][0]["quantity"] == 4
    )

    line["quantity"] = 26
    assert (
        client.put(BASE + "cart/", {"items": [line, line]}, format="json").status_code
        == 400
    )


def test_pagination_links_stay_on_the_frontend_api_proxy(client, catalog):
    first = client.get(BASE + "menu/?page_size=1")
    assert first.status_code == 200
    assert first.data["next"].startswith(BASE + "menu/?")
    assert "http" not in first.data["next"]
    second = client.get(first.data["next"])
    assert second.status_code == 200
    assert second.data["previous"].startswith(BASE + "menu/?")
    assert "page_size=1" in second.data["previous"]


@pytest.mark.parametrize("terminal_status", ["DELIVERED", "CANCELLED", "REJECTED"])
def test_active_orders_are_session_private_and_completed_links_still_work(
    client, catalog, terminal_status
):
    from datetime import timedelta
    from django.utils import timezone

    first = order(client, catalog)
    second = order(client, catalog)
    result = client.get(BASE + "orders/active/")
    assert result.status_code == 200
    assert {row["id"] for row in result.data["results"]} == {
        str(first.pk),
        str(second.pk),
    }
    assert "address" not in result.data["results"][0]
    assert APIClient().get(BASE + "orders/active/").data["results"] == []
    first.status = terminal_status
    first.save()
    second.expires_at = timezone.now() - timedelta(minutes=1)
    second.save()
    assert client.get(BASE + "orders/active/").data["results"] == []
    assert client.get(BASE + f"tracking/{first.token}/").status_code == 200


def test_active_orders_only_return_account_owner(client, catalog, admin):
    first = order(client, catalog)
    first.user = admin
    first.save()
    client.force_authenticate(admin)
    assert (
        client.get(BASE + "orders/active/").data["results"][0]["token"] == first.token
    )
    other = User.objects.create_user("other@example.com")
    client.force_authenticate(other)
    assert client.get(BASE + "orders/active/").data["results"] == []
