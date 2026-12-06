from django.db import transaction
from rest_framework import viewsets, serializers
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from common.permissions import IsRestaurantAdmin, IsOperator, role
from common.views import ManagedViewSet
from .models import MenuItem, Category, OptionGroup, Favourite
from .serializers import MenuSerializer, CategorySerializer, OptionGroupSerializer


class PublicMenuViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = MenuSerializer
    lookup_field = "slug"
    queryset = (
        MenuItem.objects.filter(published=True, category__active=True)
        .select_related("category")
        .prefetch_related("option_groups")
    )


class PublicCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = CategorySerializer
    queryset = Category.objects.filter(active=True)


class PublicOptionViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = OptionGroupSerializer
    queryset = OptionGroup.objects.prefetch_related("options")


class AdminMenuViewSet(ManagedViewSet):
    serializer_class = MenuSerializer
    queryset = MenuItem.objects.select_related("category").prefetch_related(
        "option_groups"
    )

    def get_permissions(self):
        if self.action in ["list", "retrieve", "partial_update"]:
            return [IsOperator()]
        return [IsRestaurantAdmin()]

    operation_permission = "availability"

    def partial_update(self, request, *args, **kwargs):
        if role(request.user) != "admin" and set(request.data) != {"available"}:
            raise serializers.ValidationError(
                "Staff may only change meal availability."
            )
        return super().partial_update(request, *args, **kwargs)

    @transaction.atomic
    def perform_create(self, serializer):
        from .storage import image_key

        instance = serializer.save()
        instance.image_key = image_key(instance.image)
        instance.save(update_fields=["image_key"])
        self.audit("Created", instance)

    @transaction.atomic
    def perform_update(self, serializer):
        from .storage import image_key, delete_image

        old_key = serializer.instance.image_key
        instance = serializer.save()
        instance.image_key = image_key(instance.image)
        instance.save(update_fields=["image_key"])
        if old_key and old_key != instance.image_key:
            transaction.on_commit(lambda: delete_image(old_key))
        self.audit("Updated", instance)

    def perform_destroy(self, instance):
        instance.published = False
        instance.save()
        self.audit("Archived meal", instance)

    @action(detail=False, methods=["post"])
    def images(self, request):
        from .storage import upload_image

        return Response(upload_image(request.FILES.get("image")))


class AdminCategoryViewSet(ManagedViewSet):
    serializer_class = CategorySerializer
    queryset = Category.objects.all()


class AdminOptionViewSet(ManagedViewSet):
    serializer_class = OptionGroupSerializer
    queryset = OptionGroup.objects.prefetch_related("options")


class FavouriteSerializer(serializers.Serializer):
    menuId = serializers.UUIDField()


class FavouriteView(viewsets.ViewSet):
    serializer_class = FavouriteSerializer

    def list(self, request):
        return Response(
            [
                {"menuId": str(value)}
                for value in Favourite.objects.filter(user=request.user).values_list(
                    "meal_id", flat=True
                )
            ]
        )

    def create(self, request):
        try:
            meal = MenuItem.objects.get(pk=request.data.get("menuId"), published=True)
        except (MenuItem.DoesNotExist, ValueError, TypeError):
            raise serializers.ValidationError("Meal not found.")
        Favourite.objects.get_or_create(user=request.user, meal=meal)
        return Response({"menuId": str(meal.pk)}, status=201)

    def destroy(self, request, pk=None):
        Favourite.objects.filter(user=request.user, meal_id=pk).delete()
        return Response(status=204)

    @action(detail=False, methods=["post"])
    def merge(self, request):
        ids = request.data.get("menuIds", [])
        if not isinstance(ids, list) or len(ids) > 100:
            raise serializers.ValidationError("Invalid favourites list.")
        for meal in MenuItem.objects.filter(pk__in=ids, published=True):
            Favourite.objects.get_or_create(user=request.user, meal=meal)
        return self.list(request)
