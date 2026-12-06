from decimal import Decimal
from hashlib import sha256
import json
from rest_framework.exceptions import ValidationError
from .models import MenuItem


def price_lines(data, allow_unavailable=False):
    if not isinstance(data, list) or not 1 <= len(data) <= 50:
        raise ValidationError("A bag must contain between 1 and 50 lines.")
    result = []
    for line in data:
        if not isinstance(line, dict):
            raise ValidationError("Invalid bag item.")
        ident = line.get("menuId")
        try:
            meal = (
                MenuItem.objects.select_for_update()
                .select_related("category")
                .prefetch_related("option_groups__options")
                .get(pk=ident)
            )
        except (MenuItem.DoesNotExist, ValueError, TypeError):
            raise ValidationError("A meal in your bag could not be found.")
        if not allow_unavailable and (
            not meal.published or not meal.available or not meal.category.active
        ):
            raise ValidationError(f"{meal.name} is currently unavailable.")
        quantity = line.get("quantity", 1)
        if (
            isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or not 1 <= quantity <= 50
        ):
            raise ValidationError("Meal quantities must be whole numbers from 1 to 50.")
        notes = line.get("notes", "")
        if not isinstance(notes, str) or len(notes) > 250:
            raise ValidationError("Preparation notes must be 250 characters or fewer.")
        selections = line.get("selections", {})
        if not isinstance(selections, dict):
            raise ValidationError("Invalid meal selections.")
        groups = list(meal.option_groups.all())
        known = {str(group.pk) for group in groups}
        if set(selections) - known:
            raise ValidationError("This meal contains an unsupported option group.")
        selected = []
        canonical = {}
        for group in groups:
            ids = selections.get(str(group.pk), [])
            if (
                not isinstance(ids, list)
                or any(not isinstance(value, str) for value in ids)
                or len(ids) != len(set(ids))
            ):
                raise ValidationError("Invalid or duplicate meal options.")
            minimum = max(group.min, 1 if group.required else 0)
            if not minimum <= len(ids) <= group.max:
                raise ValidationError(
                    f"Choose {minimum}–{group.max} options for {group.name}."
                )
            options = {str(option.pk): option for option in group.options.all()}
            for ident in ids:
                option = options.get(ident)
                if not option or not option.available:
                    raise ValidationError(f"{group.name} has an unavailable option.")
                selected.append(option)
            if ids:
                canonical[str(group.pk)] = sorted(ids)
        price = (
            meal.promo_price if meal.promo_price is not None else meal.price
        ) + sum((option.price for option in selected), Decimal("0"))
        fingerprint = sha256(
            json.dumps(
                [str(meal.pk), canonical, notes.strip()], sort_keys=True
            ).encode()
        ).hexdigest()
        result.append(
            {
                "meal": meal,
                "quantity": quantity,
                "notes": notes.strip(),
                "selections": canonical,
                "options": selected,
                "price": price,
                "fingerprint": fingerprint,
                "options_label": ", ".join(option.name for option in selected),
            }
        )
    return result
