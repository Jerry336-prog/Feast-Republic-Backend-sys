from django.db import transaction
from rest_framework import serializers
from common.serializers import ModelSerializer, Money
from .models import Category, OptionGroup, MenuOption, MenuItem


class CategorySerializer(ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "position", "active"]


class MenuOptionSerializer(ModelSerializer):
    id = serializers.UUIDField(required=False)
    price = Money(min_value=0)

    class Meta:
        model = MenuOption
        fields = ["id", "name", "price", "available"]


class OptionGroupSerializer(ModelSerializer):
    options = MenuOptionSerializer(many=True)

    class Meta:
        model = OptionGroup
        fields = ["id", "name", "type", "required", "min", "max", "options"]

    def validate(self, data):
        minimum = data.get("min", getattr(self.instance, "min", 0))
        maximum = data.get("max", getattr(self.instance, "max", 1))
        group_type = data.get("type", getattr(self.instance, "type", "single"))
        options = data.get("options", [])
        if minimum > maximum or maximum < 1 or group_type == "single" and maximum != 1:
            raise serializers.ValidationError(
                "Check minimum and maximum selection rules."
            )
        if options:
            if maximum > len(options) or len(
                {item["name"].strip().lower() for item in options}
            ) != len(options):
                raise serializers.ValidationError(
                    "Options must have unique names and support the maximum selections."
                )
        return data

    @transaction.atomic
    def create(self, validated_data):
        options = validated_data.pop("options")
        group = OptionGroup.objects.create(**validated_data)
        for item in options:
            item.pop("id", None)
            MenuOption.objects.create(group=group, **item)
        return group

    @transaction.atomic
    def update(self, instance, validated_data):
        options = validated_data.pop("options", None)
        instance = super().update(instance, validated_data)
        if options is not None:
            kept = []
            for item in options:
                ident = item.pop("id", None)
                if ident:
                    try:
                        option = instance.options.get(pk=ident)
                    except MenuOption.DoesNotExist:
                        if MenuOption.objects.filter(pk=ident).exists():
                            raise serializers.ValidationError(
                                "Option does not belong to this group."
                            )
                        option = MenuOption(id=ident, group=instance)
                    for key, value in item.items():
                        setattr(option, key, value)
                    option.save()
                else:
                    option = MenuOption.objects.create(group=instance, **item)
                kept.append(option.pk)
            # Keep rows referenced by historical purchases; removed choices become unavailable.
            instance.options.exclude(pk__in=kept).update(available=False)
        return instance


class MenuSerializer(ModelSerializer):
    category = serializers.CharField(source="category.name", read_only=True)
    categoryId = serializers.PrimaryKeyRelatedField(
        source="category", queryset=Category.objects.all()
    )
    promoPrice = Money(
        source="promo_price", allow_null=True, required=False, min_value=0
    )
    optionGroupIds = serializers.PrimaryKeyRelatedField(
        source="option_groups",
        queryset=OptionGroup.objects.all(),
        many=True,
        required=False,
    )
    imageTile = serializers.IntegerField(source="image_tile", read_only=True)
    price = Money(min_value=0)

    class Meta:
        model = MenuItem
        fields = [
            "id",
            "slug",
            "name",
            "description",
            "categoryId",
            "category",
            "price",
            "promoPrice",
            "image",
            "imageTile",
            "available",
            "published",
            "featured",
            "tag",
            "allergens",
            "optionGroupIds",
        ]

    def validate(self, data):
        price = data.get("price", getattr(self.instance, "price", 0))
        promo = data.get("promo_price", getattr(self.instance, "promo_price", None))
        if promo is not None and promo >= price:
            raise serializers.ValidationError(
                "Promotional price must be lower than the base price."
            )
        return data
