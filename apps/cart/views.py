from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import NotFound
from .models import Cart
from .services import replace_cart, cart_data


class CartView(APIView):
    def get(self, request):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return Response(cart_data(cart))

    def put(self, request):
        return Response(
            cart_data(replace_cart(request.user, request.data.get("items", [])))
        )


class MergeCartView(APIView):
    def post(self, request):
        return Response(
            cart_data(
                replace_cart(request.user, request.data.get("items", []), merge=True)
            )
        )


class CartItemCreateView(APIView):
    def post(self, request):
        return Response(
            cart_data(replace_cart(request.user, [request.data], merge=True)),
            status=201,
        )


class CartItemView(APIView):
    @transaction.atomic
    def patch(self, request, pk):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        lines = cart_data(cart)["items"]
        found = False
        for line in lines:
            if line["id"] == str(pk):
                line.update(request.data)
                found = True
        if not found:
            raise NotFound()
        return Response(cart_data(replace_cart(request.user, lines)))

    def delete(self, request, pk):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        deleted, _ = cart.items.filter(pk=pk).delete()
        if not deleted:
            raise NotFound()
        return Response(status=204)
