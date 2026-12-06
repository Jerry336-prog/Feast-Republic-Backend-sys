import logging
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.views import exception_handler as default_handler
from rest_framework.response import Response

logger = logging.getLogger("feast")


def exception_handler(exc, context):
    response = default_handler(exc, context)
    if response is None and isinstance(exc, (IntegrityError, ProtectedError)):
        return Response(
            {
                "detail": "This change conflicts with an existing record or historical transaction."
            },
            status=409,
        )
    if response is None and isinstance(exc, DjangoValidationError):
        return Response({"detail": "; ".join(exc.messages)}, status=400)
    if response is not None:
        data = response.data
        if isinstance(data, dict) and "detail" not in data:
            messages = []
            for key, value in data.items():
                messages.append(
                    f"{key}: "
                    + ", ".join(map(str, value if isinstance(value, list) else [value]))
                )
            response.data = {"detail": " ".join(messages), "errors": data}
    return response
