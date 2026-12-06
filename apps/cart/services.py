from rest_framework.exceptions import ValidationError
from django.db import transaction
from .models import Cart, CartItem, CartItemOption
from apps.menu.services import price_lines


@transaction.atomic
def replace_cart(user, items, merge=False):
    cart, _ = Cart.objects.get_or_create(user=user)
    cart = Cart.objects.select_for_update().get(pk=cart.pk)
    if not items:
        if not merge:
            cart.items.all().delete()
        return cart
    lines = price_lines(items)
    combined = {}
    for line in lines:
        key = line["fingerprint"]
        if key in combined:
            combined[key]["quantity"] += line["quantity"]
            if combined[key]["quantity"] > 50:
                raise ValidationError("A customized meal cannot exceed 50 portions.")
        else:
            combined[key] = line
    lines = list(combined.values())
    if not merge:
        cart.items.all().delete()
    for line in lines:
        item, created = CartItem.objects.get_or_create(
            cart=cart,
            fingerprint=line["fingerprint"],
            defaults={
                "meal": line["meal"],
                "quantity": line["quantity"],
                "notes": line["notes"],
            },
        )
        # Max rather than sum makes repeated login/StrictMode merge requests idempotent.
        item.quantity = (
            max(item.quantity, line["quantity"]) if merge else line["quantity"]
        )
        item.save()
        if created:
            CartItemOption.objects.bulk_create(
                [CartItemOption(item=item, option=option) for option in line["options"]]
            )
    return cart


def cart_data(cart):
    items = []
    for item in cart.items.select_related("meal").prefetch_related(
        "selected_options__option__group"
    ):
        options = [selection.option for selection in item.selected_options.all()]
        selections = {}
        for option in options:
            selections.setdefault(str(option.group_id), []).append(str(option.pk))
        price = (
            item.meal.promo_price
            if item.meal.promo_price is not None
            else item.meal.price
        ) + sum(option.price for option in options)
        items.append(
            {
                "id": str(item.pk),
                "key": item.fingerprint,
                "menuId": str(item.meal_id),
                "name": item.meal.name,
                "image": item.meal.image,
                "imageTile": item.meal.image_tile,
                "quantity": item.quantity,
                "notes": item.notes,
                "selections": selections,
                "optionsLabel": ", ".join(option.name for option in options),
                "price": float(price),
            }
        )
    return {"items": items}
