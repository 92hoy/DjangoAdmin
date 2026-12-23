"""DRF serializers for ERP domain API."""

from rest_framework import serializers

from apps.erp.models import InventoryTransaction, Supplier, Warehouse


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = [
            "id",
            "code",
            "name",
            "contact_name",
            "contact_email",
            "phone",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ["id", "code", "name", "location", "capacity", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class InventoryTransactionSerializer(serializers.ModelSerializer):
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    supplier_code = serializers.CharField(source="supplier.code", read_only=True, default=None)

    class Meta:
        model = InventoryTransaction
        fields = [
            "id",
            "reference_no",
            "warehouse",
            "warehouse_code",
            "supplier",
            "supplier_code",
            "sku",
            "tx_type",
            "quantity",
            "unit_cost",
            "memo",
            "transacted_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
