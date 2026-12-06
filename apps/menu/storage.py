import io, secrets
from urllib.parse import quote
import httpx
from PIL import Image, UnidentifiedImageError
from django.conf import settings
from rest_framework.exceptions import ValidationError, APIException


class StorageUnavailable(APIException):
    status_code = 502
    default_detail = (
        "Image storage is unavailable. Please check the backend Supabase configuration."
    )


def storage_headers():
    key = settings.SUPABASE_SERVICE_ROLE_KEY
    if not key or not settings.SUPABASE_URL:
        raise ValidationError("Supabase Storage server credentials are not configured.")
    headers = {"apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def upload_image(file):
    if (
        not file
        or file.size > 2 * 1024 * 1024
        or file.content_type not in ["image/jpeg", "image/png", "image/webp"]
    ):
        raise ValidationError("Choose a JPG, PNG or WebP image smaller than 2 MB.")
    try:
        image = Image.open(file)
        if image.width * image.height > 20_000_000:
            raise ValidationError("This image is too large in pixel dimensions.")
        image.load()
        image = image.convert("RGB")
        image.thumbnail((1600, 1600))
        buffer = io.BytesIO()
        image.save(buffer, format="WEBP", quality=85)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValidationError("The uploaded file is not a valid image.")
    key = f"menu/{secrets.token_hex(16)}.webp"
    bucket = settings.SUPABASE_STORAGE_BUCKET
    headers = storage_headers()
    try:
        response = httpx.post(
            f"{settings.SUPABASE_URL}/storage/v1/object/{quote(bucket, safe='')}/{key}",
            headers={**headers, "Content-Type": "image/webp", "x-upsert": "false"},
            content=buffer.getvalue(),
            timeout=30,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        raise StorageUnavailable()
    url = f"{settings.SUPABASE_URL}/storage/v1/object/public/{quote(bucket, safe='')}/{key}"
    return {"url": url, "key": key}


def delete_image(key):
    if not key.startswith("menu/") or ".." in key:
        return
    try:
        httpx.request(
            "DELETE",
            f"{settings.SUPABASE_URL}/storage/v1/object/{settings.SUPABASE_STORAGE_BUCKET}",
            headers=storage_headers(),
            json={"prefixes": [key]},
            timeout=15,
        ).raise_for_status()
    except (httpx.HTTPError, ValidationError):
        import logging

        logging.getLogger("feast").warning(
            "An unused meal image could not be removed; storage cleanup needs a retry."
        )


def image_key(url):
    base = f"{settings.SUPABASE_URL}/storage/v1/object/public/{settings.SUPABASE_STORAGE_BUCKET}/"
    return (
        url[len(base) :]
        if settings.SUPABASE_URL
        and url.startswith(base)
        and url[len(base) :].startswith("menu/")
        else ""
    )
