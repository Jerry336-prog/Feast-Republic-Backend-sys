from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.middleware.csrf import get_token, rotate_token
from django.utils.decorators import method_decorator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.utils import get_md5_hash_password
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from common.permissions import IsRestaurantAdmin
from .models import Profile, Address
from .serializers import (
    UserSerializer,
    RegistrationSerializer,
    StaffSerializer,
    AddressSerializer,
)
from .services import set_auth_cookies, password_email


@method_decorator(csrf_protect, name="dispatch")
class PublicAuthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class CsrfView(PublicAuthView):
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class RegisterView(PublicAuthView):
    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        rotate_token(request)
        return set_auth_cookies(Response(UserSerializer(user).data, status=201), user)


class LoginView(PublicAuthView):
    def post(self, request):
        email = str(request.data.get("email", "")).strip().lower()
        password = request.data.get("password", "")
        if not isinstance(password, str) or len(password) > 128:
            raise serializers.ValidationError("Invalid email or password.")
        user = authenticate(request, username=email, password=password)
        if not user or not user.is_active:
            return Response({"detail": "Invalid email or password."}, status=401)
        Profile.objects.get_or_create(
            user=user,
            defaults={
                "name": user.first_name or email,
                "role": "admin" if user.is_superuser else "customer",
            },
        )
        rotate_token(request)
        return set_auth_cookies(Response(UserSerializer(user).data), user)


class RefreshView(PublicAuthView):
    def post(self, request):
        try:
            token = RefreshToken(request.COOKIES.get("feast_refresh", ""))
            user = User.objects.get(pk=token["user_id"], is_active=True)
            claim = settings.SIMPLE_JWT.get("REVOKE_TOKEN_CLAIM", "hash_password")
            if token.get(claim) != get_md5_hash_password(user.password):
                return Response({"detail": "Please sign in again."}, status=401)
            token.blacklist()
            return set_auth_cookies(Response({"detail": "Session refreshed."}), user)
        except (TokenError, User.DoesNotExist, KeyError):
            return Response({"detail": "Please sign in again."}, status=401)


class LogoutView(PublicAuthView):
    def post(self, request):
        try:
            RefreshToken(request.COOKIES.get("feast_refresh", "")).blacklist()
        except TokenError:
            pass
        request.session.flush()
        response = Response({"detail": "Signed out."})
        for name in ["feast_access", "feast_refresh"]:
            response.delete_cookie(
                name, path="/", samesite=settings.JWT_COOKIE_SAMESITE
            )
        return response


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class PasswordResetView(PublicAuthView):
    def post(self, request):
        email = serializers.EmailField().run_validation(request.data.get("email"))
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            password_email(user)
        return Response(
            {
                "detail": "If this address belongs to an account, password instructions will be sent."
            }
        )


class PasswordConfirmView(PublicAuthView):
    def post(self, request):
        try:
            user = User.objects.get(
                pk=force_str(urlsafe_base64_decode(str(request.data.get("uid", "")))),
                is_active=True,
            )
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise serializers.ValidationError("Invalid or expired password link.")
        if not default_token_generator.check_token(
            user, str(request.data.get("token", ""))
        ):
            raise serializers.ValidationError("Invalid or expired password link.")
        password = serializers.CharField(max_length=128).run_validation(
            request.data.get("password")
        )
        if request.data.get("confirm", password) != password:
            raise serializers.ValidationError("Passwords do not match.")
        validate_password(password, user)
        user.set_password(password)
        user.save()
        return Response({"detail": "Password updated. Please sign in."})


class PasswordChangeView(APIView):
    def post(self, request):
        user = request.user
        if not user.check_password(str(request.data.get("old_password", ""))):
            raise serializers.ValidationError("Current password is incorrect.")
        password = serializers.CharField(max_length=128).run_validation(
            request.data.get("new_password")
        )
        if request.data.get("confirm", password) != password:
            raise serializers.ValidationError("Passwords do not match.")
        validate_password(password, user)
        user.set_password(password)
        user.save()
        return set_auth_cookies(Response({"detail": "Password updated."}), user)


class AddressViewSet(viewsets.ModelViewSet):
    serializer_class = AddressSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Address.objects.none()
        return Address.objects.filter(user=self.request.user).select_related("zone")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class StaffViewSet(viewsets.ModelViewSet):
    permission_classes = [IsRestaurantAdmin]
    serializer_class = StaffSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    queryset = User.objects.filter(profile__role__in=["admin", "staff"]).select_related(
        "profile"
    )

    def perform_create(self, serializer):
        from apps.restaurant.models import AuditLog

        user = serializer.save()
        AuditLog.objects.create(
            actor=self.request.user,
            action="Created staff account",
            resource="accounts.user",
            resource_id=str(user.pk),
        )

    def perform_update(self, serializer):
        from apps.restaurant.models import AuditLog

        user = serializer.save()
        AuditLog.objects.create(
            actor=self.request.user,
            action="Updated staff access",
            resource="accounts.user",
            resource_id=str(user.pk),
        )


class CustomerViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsRestaurantAdmin]
    serializer_class = UserSerializer
    queryset = User.objects.filter(profile__role="customer").select_related("profile")
