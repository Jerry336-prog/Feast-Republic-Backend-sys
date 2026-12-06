import re
from rest_framework.exceptions import ValidationError


def phone_number(value):
    value = re.sub(r"[\s()-]", "", value)
    if not re.fullmatch(r"(?:0|\+?234)[789]\d{9}", value):
        raise ValidationError("Enter a valid Nigerian phone number.")
    return value
