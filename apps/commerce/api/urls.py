"""DRF ViewSets and URL routing for Commerce domain API."""

from django.urls import include, path
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.routers import DefaultRouter

from apps.commerce.api.serializers import (
    CategorySerializer,
    OrderSerializer,
    ProductSerializer,
)
from apps.commerce.models import Category, Order, Product
from core.api.mixins import AuditedModelViewSetMixin


@extend_schema(tags=["Commerce"])
class CategoryViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Category.objects.select_related("parent").all()
    serializer_class = CategorySerializer
    filterset_fields = ["is_active", "parent"]
    search_fields = ["name", "slug"]
    ordering_fields = ["sort_order", "name"]


@extend_schema(tags=["Commerce"])
class ProductViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Product.objects.select_related("category").all()
    serializer_class = ProductSerializer
    filterset_fields = ["status", "category"]
    search_fields = ["sku", "name", "description"]
    ordering_fields = ["price", "stock_quantity", "created_at"]


@extend_schema(tags=["Commerce"])
class OrderViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Order.objects.prefetch_related("items__product").all()
    serializer_class = OrderSerializer
    filterset_fields = ["status"]
    search_fields = ["order_number", "customer_name", "customer_email"]
    ordering_fields = ["ordered_at", "total_amount"]


router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="commerce-category")
router.register("products", ProductViewSet, basename="commerce-product")
router.register("orders", OrderViewSet, basename="commerce-order")

urlpatterns = [path("", include(router.urls))]
