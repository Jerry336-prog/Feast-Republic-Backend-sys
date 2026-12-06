from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from rest_framework_simplejwt.tokens import RefreshToken
from apps.notifications.services import queue_email


def set_auth_cookies(response, user):
    token = RefreshToken.for_user(user)
    common = {
        "httponly": True,
        "secure": not settings.DEBUG,
        "samesite": settings.JWT_COOKIE_SAMESITE,
        "path": "/",
    }
    response.set_cookie("feast_access", str(token.access_token), max_age=900, **common)
    response.set_cookie("feast_refresh", str(token), max_age=7 * 86400, **common)
    return response


def password_email(user):
    token = default_token_generator.make_token(user)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
    queue_email(
        user.email,
        "Your Feast Republic password link",
        f"Choose a password for your Feast Republic account:\n{link}\n\nThis link expires in one hour. If you did not request it, ignore this message.",
    )
