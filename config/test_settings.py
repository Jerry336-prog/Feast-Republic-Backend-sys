from .settings import *  # noqa: F403
from .settings import REST_FRAMEWORK as BASE_REST_FRAMEWORK

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PAYSTACK_SECRET_KEY = "sk_test_automated_test_only"
PAYSTACK_WEBHOOK_SECRET = "whsec_test_only"
REST_FRAMEWORK = {**BASE_REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}
SECURE_SSL_REDIRECT = False
DEBUG = True
