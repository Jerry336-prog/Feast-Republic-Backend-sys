from django.conf import settings
from django.db import models
from django.db.models import Q
from common.models import Record


class Category(Record):
    name = models.CharField(max_length=100, unique=True)
    position = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "name"]


class OptionGroup(Record):
    name = models.CharField(max_length=100, unique=True)
    type = models.CharField(
        max_length=10,
        choices=[("single", "Single"), ("multiple", "Multiple")],
        default="single",
    )
    required = models.BooleanField(default=False)
    min = models.PositiveSmallIntegerField(default=0)
    max = models.PositiveSmallIntegerField(default=1)


class MenuOption(Record):
    group = models.ForeignKey(
        OptionGroup, on_delete=models.CASCADE, related_name="options"
    )
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    available = models.BooleanField(default=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "name"], name="unique_option_name"
            ),
            models.CheckConstraint(
                condition=Q(price__gte=0), name="option_price_nonnegative"
            ),
        ]


class MenuItem(Record):
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True)
    description = models.TextField()
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="meals"
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    promo_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    image = models.URLField(max_length=1000, blank=True)
    image_tile = models.PositiveSmallIntegerField(null=True, blank=True)
    image_key = models.CharField(max_length=255, blank=True)
    available = models.BooleanField(default=True)
    published = models.BooleanField(default=True)
    featured = models.BooleanField(default=False)
    tag = models.CharField(max_length=80, blank=True)
    allergens = models.TextField(blank=True)
    option_groups = models.ManyToManyField(
        OptionGroup, through="MenuItemOptionGroup", blank=True
    )

    class Meta:
        ordering = ["-featured", "name"]
        indexes = [models.Index(fields=["published", "available"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0), name="meal_price_nonnegative"
            ),
            models.CheckConstraint(
                condition=Q(promo_price__isnull=True)
                | Q(promo_price__gte=0, promo_price__lt=models.F("price")),
                name="valid_meal_promo",
            ),
        ]


class MenuItemOptionGroup(Record):
    meal = models.ForeignKey(MenuItem, on_delete=models.CASCADE)
    group = models.ForeignKey(OptionGroup, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["meal", "group"], name="unique_meal_group")
        ]


class Favourite(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    meal = models.ForeignKey(MenuItem, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "meal"], name="unique_favourite")
        ]
