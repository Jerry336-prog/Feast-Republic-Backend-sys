from django.conf import settings
from django.db import models
from common.models import Record


class Cart(Record):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)


class CartItem(Record):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    meal = models.ForeignKey("menu.MenuItem", on_delete=models.CASCADE)
    quantity = models.PositiveSmallIntegerField(default=1)
    notes = models.CharField(max_length=250, blank=True)
    fingerprint = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "fingerprint"], name="unique_cart_line"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1, quantity__lte=50),
                name="cart_quantity_limits",
            ),
        ]


class CartItemOption(Record):
    item = models.ForeignKey(
        CartItem, on_delete=models.CASCADE, related_name="selected_options"
    )
    option = models.ForeignKey("menu.MenuOption", on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["item", "option"], name="unique_cart_option"
            )
        ]
