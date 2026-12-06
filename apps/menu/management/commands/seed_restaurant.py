"""Idempotent sample catalogue. Existing edited records are not overwritten."""

import json, uuid
from pathlib import Path
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.menu.models import Category, OptionGroup, MenuOption, MenuItem
from apps.deliveries.models import DeliveryZone
from apps.promotions.models import Promotion
from apps.restaurant.models import RestaurantSettings


def stable_id(value):
    return uuid.uuid5(uuid.NAMESPACE_URL, "feast-republic:" + value)


class Command(BaseCommand):
    help = "Create the initial Nigerian food catalogue without duplicating or overwriting records."

    @transaction.atomic
    def handle(self, *args, **options):
        data = json.loads(Path(__file__).with_name("catalog_seed.json").read_text())
        cats = {}
        groups = {}
        for entry in data["categories"]:
            record, _ = Category.objects.get_or_create(
                name=entry["name"],
                defaults={"id": stable_id(entry["id"]), "position": entry["position"]},
            )
            cats[entry["id"]] = record
        for entry in data["optionGroups"]:
            group, _ = OptionGroup.objects.get_or_create(
                name=entry["name"],
                defaults={
                    "id": stable_id(entry["id"]),
                    "type": entry["type"],
                    "required": entry["required"],
                    "min": entry["min"],
                    "max": entry["max"],
                },
            )
            groups[entry["id"]] = group
            for option in entry["options"]:
                MenuOption.objects.get_or_create(
                    group=group,
                    name=option["name"],
                    defaults={
                        "id": stable_id(entry["id"] + ":" + option["id"]),
                        "price": option["price"],
                        "available": option["available"],
                    },
                )
        for entry in data["menu"]:
            record, created = MenuItem.objects.get_or_create(
                slug=entry["slug"],
                defaults={
                    "id": stable_id("meal:" + entry["id"]),
                    "name": entry["name"],
                    "description": entry["description"],
                    "category": cats[entry["categoryId"]],
                    "price": entry["price"],
                    "promo_price": entry.get("promoPrice"),
                    "image": "",
                    "image_tile": entry.get("imageTile"),
                    "available": True,
                    "published": True,
                    "featured": entry["featured"],
                    "tag": entry["tag"],
                    "allergens": entry["allergens"],
                },
            )
            if created:
                record.option_groups.set(
                    [groups[key] for key in entry["optionGroupIds"]]
                )
        for entry in data["zones"]:
            DeliveryZone.objects.get_or_create(
                name=entry["name"],
                defaults={"id": stable_id(entry["id"]), "fee": entry["fee"]},
            )
        for entry in data["promotions"]:
            Promotion.objects.get_or_create(
                code=entry["code"],
                defaults={
                    "id": stable_id(entry["id"]),
                    "name": entry["name"],
                    "type": entry["type"],
                    "value": entry["value"],
                    "minimum": entry["minimum"],
                    "max_discount": entry["maxDiscount"],
                    "start": entry["start"],
                    "end": entry["end"],
                    "limit": entry["limit"],
                    "description": entry["description"],
                },
            )
        RestaurantSettings.objects.get_or_create(pk=1)
        self.stdout.write(
            self.style.SUCCESS(
                "Restaurant catalogue is ready. Existing records were preserved."
            )
        )
