"""DRF ViewSets and URL routing for ERP domain API."""

from django.urls import include, path
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.routers import DefaultRouter

from apps.erp.api.serializers import (
    InventoryTransactionSerializer,
    SupplierSerializer,
    WarehouseSerializer,
)
from apps.erp.models import InventoryTransaction, Supplier, Warehouse
from core.api.mixins import AuditedModelViewSetMixin


@extend_schema(tags=["ERP"])
class SupplierViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    filterset_fields = ["status"]
    search_fields = ["code", "name", "contact_name", "contact_email"]
    ordering_fields = ["code", "name"]


@extend_schema(tags=["ERP"])
class WarehouseViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Warehouse.objects.all()
    serializer_class = WarehouseSerializer
    filterset_fields = ["is_active"]
    search_fields = ["code", "name", "location"]
    ordering_fields = ["code", "capacity"]


@extend_schema(tags=["ERP"])
class InventoryTransactionViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = InventoryTransaction.objects.select_related("warehouse", "supplier").all()
    serializer_class = InventoryTransactionSerializer
    filterset_fields = ["tx_type", "warehouse", "supplier", "sku"]
    search_fields = ["reference_no", "sku", "memo"]
    ordering_fields = ["transacted_at", "quantity"]


router = DefaultRouter()
router.register("suppliers", SupplierViewSet, basename="erp-supplier")
router.register("warehouses", WarehouseViewSet, basename="erp-warehouse")
router.register("inventory-transactions", InventoryTransactionViewSet, basename="erp-inventory-tx")

urlpatterns = [path("", include(router.urls))]
