"""Schema annotations for service endpoints and the HttpOnly cookie boundary."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.utils import extend_schema, OpenApiTypes


class CookieAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "common.authentication.CookieJWTAuthentication"
    name = "cookieJwt"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": "feast_access",
            "description": "JWT issued by login. Unsafe requests additionally require the csrftoken cookie and X-CSRFToken header.",
        }


def annotate_endpoints(modules):
    from rest_framework.views import APIView
    from rest_framework.viewsets import ViewSetMixin
    from apps.accounts.serializers import RegistrationSerializer, UserSerializer
    from apps.orders.serializers import CheckoutSerializer, OrderSerializer
    from apps.restaurant.serializers import SettingsSerializer, ContactSerializer

    requests = {
        "RegisterView": RegistrationSerializer,
        "CheckoutView": CheckoutSerializer,
        "ContactView": ContactSerializer,
        "AdminSettingsView": SettingsSerializer,
        "MeView": UserSerializer,
    }
    responses = {
        "RegisterView": UserSerializer,
        "LoginView": UserSerializer,
        "MeView": UserSerializer,
        "TrackingView": OrderSerializer,
        "SettingsView": SettingsSerializer,
        "AdminSettingsView": SettingsSerializer,
    }
    for module in modules:
        for name, cls in vars(module).items():
            if (
                not isinstance(cls, type)
                or cls.__module__ != module.__name__
                or not issubclass(cls, APIView)
                or issubclass(cls, ViewSetMixin)
            ):
                continue
            for method in ["get", "post", "put", "patch", "delete"]:
                if method not in cls.__dict__:
                    continue
                request = (
                    requests.get(name, OpenApiTypes.OBJECT)
                    if method in ["post", "put", "patch"]
                    else None
                )
                response = responses.get(name, OpenApiTypes.OBJECT)
                if name == "ReceiptView":
                    response = OpenApiTypes.BINARY
                if name == "ExportView":
                    response = OpenApiTypes.STR
                setattr(
                    cls,
                    method,
                    extend_schema(
                        request=request,
                        responses=response,
                        description=(cls.__doc__ or name).strip(),
                    )(getattr(cls, method)),
                )
