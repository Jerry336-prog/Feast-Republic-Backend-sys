from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from apps.accounts import views as accounts
from apps.menu import views as menu
from apps.cart import views as cart
from apps.orders import views as orders
from apps.payments import views as payments
from apps.deliveries import views as deliveries
from apps.promotions import views as promotions
from apps.restaurant import views as restaurant
from apps.notifications import views as notifications
from apps.reports import views as reports
from common.schema import annotate_endpoints

annotate_endpoints(
    [
        accounts,
        menu,
        cart,
        orders,
        payments,
        deliveries,
        promotions,
        restaurant,
        notifications,
        reports,
    ]
)
router = DefaultRouter()
for prefix, view, basename in [
    ("categories", menu.PublicCategoryViewSet, "categories"),
    ("menu", menu.PublicMenuViewSet, "menu"),
    ("menu-options", menu.PublicOptionViewSet, "options"),
    ("delivery-zones", deliveries.PublicZoneViewSet, "zones"),
    ("offers", promotions.PublicPromotionViewSet, "offers"),
    ("addresses", accounts.AddressViewSet, "addresses"),
    ("favourites", menu.FavouriteView, "favourites"),
    ("orders", orders.OrderViewSet, "orders"),
    ("notifications", notifications.NotificationsViewSet, "notifications"),
    ("admin/menu", menu.AdminMenuViewSet, "admin-menu"),
    ("admin/categories", menu.AdminCategoryViewSet, "admin-categories"),
    ("admin/menu-options", menu.AdminOptionViewSet, "admin-options"),
    ("admin/delivery-zones", deliveries.AdminZoneViewSet, "admin-zones"),
    ("admin/promotions", promotions.AdminPromotionViewSet, "admin-promotions"),
    ("admin/orders", orders.AdminOrderViewSet, "admin-orders"),
    ("admin/customers", accounts.CustomerViewSet, "admin-customers"),
    ("admin/staff", accounts.StaffViewSet, "admin-staff"),
    ("admin/notifications", notifications.NotificationsViewSet, "admin-notifications"),
    ("admin/audit-logs", restaurant.AuditViewSet, "audit"),
]:
    router.register(prefix, view, basename=basename)
api = [
    path("health/", restaurant.HealthView.as_view()),
    path("auth/csrf/", accounts.CsrfView.as_view()),
    path("auth/register/", accounts.RegisterView.as_view()),
    path("auth/login/", accounts.LoginView.as_view()),
    path("auth/logout/", accounts.LogoutView.as_view()),
    path("auth/refresh/", accounts.RefreshView.as_view()),
    path("auth/me/", accounts.MeView.as_view()),
    path("auth/password-reset/", accounts.PasswordResetView.as_view()),
    path("auth/password-reset/confirm/", accounts.PasswordConfirmView.as_view()),
    path("auth/password-change/", accounts.PasswordChangeView.as_view()),
    path("cart/", cart.CartView.as_view()),
    path("cart/merge/", cart.MergeCartView.as_view()),
    path("cart/items/", cart.CartItemCreateView.as_view()),
    path("cart/items/<uuid:pk>/", cart.CartItemView.as_view()),
    path("checkout/validate/", orders.CheckoutView.as_view()),
    path("tracking/<str:token>/", orders.TrackingView.as_view()),
    path("receipts/<uuid:pk>/", orders.ReceiptView.as_view()),
    path("payments/initialize/", payments.InitializeView.as_view()),
    path("payments/verify/", payments.VerifyView.as_view()),
    path("payments/webhook/", payments.WebhookView.as_view()),
    path("admin/payments/", payments.TransactionsView.as_view()),
    path("admin/payments/<uuid:pk>/", payments.TransactionsView.as_view()),
    path("admin/refunds/", payments.RefundView.as_view()),
    path("admin/refunds/<uuid:pk>/submit/", payments.SubmitRefundView.as_view()),
    path("restaurant/", restaurant.SettingsView.as_view()),
    path("contact/", restaurant.ContactView.as_view()),
    path("admin/settings/", restaurant.AdminSettingsView.as_view()),
    path("admin/dashboard/", reports.DashboardView.as_view()),
    path("admin/reports/sales/", reports.ReportsView.as_view()),
    path("admin/reports/export/", reports.ExportView.as_view()),
    path("promotions/validate/", promotions.ValidatePromotionView.as_view()),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("", include(router.urls)),
]
urlpatterns = [path("django-admin/", admin.site.urls), path("api/v1/", include(api))]
