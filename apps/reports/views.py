from django.http import HttpResponse
from django.db.models import Sum, Count
from rest_framework.views import APIView
from rest_framework.response import Response
from common.permissions import IsRestaurantAdmin, role
from rest_framework.permissions import BasePermission


class WorkspacePermission(BasePermission):
    def has_permission(self, request, view):
        return role(request.user) in ["admin", "staff"]


from apps.accounts.models import Profile
from apps.orders.models import OrderItem
from .services import filtered_orders, analytics, csv_report


class DashboardView(APIView):
    permission_classes = [WorkspacePermission]
    operation_permission = "orders"

    def get(self, request):
        orders = filtered_orders(request.query_params)
        data = analytics(orders)
        data["registeredCustomers"] = Profile.objects.filter(role="customer").count()
        data["bestSelling"] = list(
            OrderItem.objects.filter(order__in=orders, order__payment_status="PAID")
            .values("name")
            .annotate(quantity=Sum("quantity"))
            .order_by("-quantity")[:5]
        )
        data["statusDistribution"] = list(
            orders.values("status").annotate(count=Count("id"))
        )
        data["revenueTrend"] = list(
            orders.filter(payment_status="PAID")
            .values("created_at__date")
            .annotate(revenue=Sum("total"))
            .order_by("created_at__date")
        )
        if role(request.user) != "admin":
            for key in [
                "grossRevenue",
                "refundedValue",
                "netRevenue",
                "averageOrderValue",
                "discounts",
                "revenueTrend",
                "registeredCustomers",
            ]:
                data.pop(key, None)
        return Response(data)


class ReportsView(APIView):
    permission_classes = [IsRestaurantAdmin]

    def get(self, request):
        return Response(analytics(filtered_orders(request.query_params)))


class ExportView(APIView):
    permission_classes = [IsRestaurantAdmin]

    def get(self, request):
        response = HttpResponse(
            csv_report(
                filtered_orders(request.query_params),
                request.query_params.get("kind", "orders"),
            ),
            content_type="text/csv; charset=utf-8",
        )
        response["Content-Disposition"] = (
            'attachment; filename="feast-republic-report.csv"'
        )
        return response
