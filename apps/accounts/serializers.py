from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from common.permissions import role
from common.serializers import ModelSerializer
from common.validators import phone_number
from .models import Profile, Address
from apps.deliveries.models import DeliveryZone


class UserSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    name = serializers.CharField(source="profile.name")
    phone = serializers.CharField(
        source="profile.phone", required=False, allow_blank=True
    )
    role = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    active = serializers.BooleanField(source="is_active", read_only=True)

    class Meta:
        model = User
        fields = ["id", "name", "email", "phone", "role", "permissions", "active"]

    def get_role(self, obj) -> str:
        return role(obj)

    def get_permissions(self, obj) -> list[str]:
        return getattr(getattr(obj, "profile", None), "permissions", [])

    @transaction.atomic
    def update(self, instance, validated_data):
        profile = validated_data.pop("profile", {})
        email = validated_data.get("email", instance.email).lower()
        if User.objects.filter(username=email).exclude(pk=instance.pk).exists():
            raise serializers.ValidationError(
                "That email address is already registered."
            )
        instance.email = email
        instance.username = email
        instance.save()
        info, _ = Profile.objects.get_or_create(
            user=instance, defaults={"name": instance.first_name or email}
        )
        for key, value in profile.items():
            setattr(info, key, value)
        info.save()
        return instance


class RegistrationSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, max_length=128)
    confirm = serializers.CharField(write_only=True, required=False)

    def validate(self, data):
        data["email"] = data["email"].lower()
        if User.objects.filter(username=data["email"]).exists():
            raise serializers.ValidationError(
                "That email address is already registered."
            )
        if data.get("confirm", data["password"]) != data["password"]:
            raise serializers.ValidationError("Passwords do not match.")
        validate_password(
            data["password"],
            User(username=data["email"], email=data["email"], first_name=data["name"]),
        )
        return data

    @transaction.atomic
    def create(self, data):
        user = User.objects.create_user(
            username=data["email"], email=data["email"], password=data["password"]
        )
        Profile.objects.create(user=user, name=data["name"])
        return user


class AddressSerializer(ModelSerializer):
    zoneId = serializers.PrimaryKeyRelatedField(
        source="zone", queryset=DeliveryZone.objects.filter(active=True)
    )

    class Meta:
        model = Address
        fields = ["id", "label", "name", "phone", "address", "zoneId"]

    def validate_phone(self, value):
        return phone_number(value)


class StaffSerializer(serializers.Serializer):
    id = serializers.CharField(read_only=True)
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=["staff", "admin"])
    active = serializers.BooleanField(default=True)
    permissions = serializers.ListField(
        child=serializers.ChoiceField(
            choices=["orders", "kitchen", "deliveries", "availability"]
        ),
        required=False,
        default=list,
    )

    def to_representation(self, instance):
        return UserSerializer(instance).data

    def validate(self, data):
        email = data.get("email", getattr(self.instance, "email", "")).lower()
        if (
            User.objects.filter(username=email)
            .exclude(pk=getattr(self.instance, "pk", None))
            .exists()
        ):
            raise serializers.ValidationError("That email is already registered.")
        if self.instance and (
            self.instance.is_superuser or self.instance == self.context["request"].user
        ):
            if (
                data.get("active", True) is False
                or data.get("role", "admin") != "admin"
            ):
                raise serializers.ValidationError(
                    "You cannot deactivate or demote this administrator."
                )
        data["email"] = email
        return data

    @transaction.atomic
    def create(self, data):
        user = User.objects.create_user(
            username=data["email"], email=data["email"], is_active=data["active"]
        )
        user.set_unusable_password()
        user.save()
        Profile.objects.create(
            user=user,
            name=data["name"],
            role=data["role"],
            permissions=data.get("permissions", []),
        )
        from .services import password_email

        password_email(user)
        return user

    @transaction.atomic
    def update(self, user, data):
        user.email = data.get("email", user.email)
        user.username = user.email
        user.is_active = data.get("active", user.is_active)
        user.save()
        profile = user.profile
        for key in ["name", "role", "permissions"]:
            if key in data:
                setattr(profile, key, data[key])
        profile.save()
        return user
