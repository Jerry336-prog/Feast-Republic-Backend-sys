from rest_framework.permissions import BasePermission


def role(user):
    if not user or not user.is_authenticated or not user.is_active:
        return "anonymous"
    if user.is_superuser:
        return "admin"
    return getattr(getattr(user, "profile", None), "role", "customer")


def has_permission(user, permission):
    if role(user) == "admin":
        return True
    return role(user) == "staff" and permission in getattr(
        user.profile, "permissions", []
    )


class IsRestaurantAdmin(BasePermission):
    def has_permission(self, request, view):
        return role(request.user) == "admin"


class IsOperator(BasePermission):
    def has_permission(self, request, view):
        permission = getattr(view, "operation_permission", "orders")
        return has_permission(request.user, permission)
