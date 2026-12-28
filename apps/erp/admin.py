"""ERP Django Admin registrations inheriting `BasePortableAdmin`."""

from __future__ import annotations

from django.contrib import admin

from apps.erp.models import InventoryTransaction, Supplier, Warehouse
from core.admin import BasePortableAdmin

TX_TYPE_TONES = {
    InventoryTransaction.TxType.INBOUND: "success",
    InventoryTransaction.TxType.OUTBOUND: "warning",
    InventoryTransaction.TxType.ADJUSTMENT: "info",
}


@admin.register(Supplier)
class SupplierAdmin(BasePortableAdmin):
    sidebar_icon = "local_shipping"
    list_display = ("code", "name", "contact_name", "contact_email", "phone", "status_badge", "updated_at")
    list_filter = ("status",)
    search_fields = ("code", "name", "contact_name", "contact_email")
    ordering = ("code",)
    export_fields = ("id", "code", "name", "contact_name", "contact_email", "phone", "status")

    @admin.display(description="Status", ordering="status")
    def status_badge(self, obj: Supplier):
        tone = "success" if obj.status == Supplier.Status.ACTIVE else "danger"
        return self.render_badge(obj.get_status_display(), tone)


@admin.register(Warehouse)
class WarehouseAdmin(BasePortableAdmin):
    sidebar_icon = "warehouse"
    list_display = ("code", "name", "location", "capacity", "active_badge", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name", "location")
    ordering = ("code",)
    export_fields = ("id", "code", "name", "location", "capacity", "is_active")

    @admin.display(description="Status", ordering="is_active")
    def active_badge(self, obj: Warehouse):
        return self.render_badge("Active" if obj.is_active else "Inactive", "success" if obj.is_active else "neutral")


@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(BasePortableAdmin):
    sidebar_icon = "swap_horiz"
    list_display = (
        "reference_no",
        "tx_type_badge",
        "sku",
        "warehouse",
        "supplier",
        "quantity",
        "unit_cost_display",
        "transacted_at",
    )
    list_filter = ("tx_type", "warehouse", "supplier", "transacted_at")
    search_fields = ("reference_no", "sku", "memo")
    list_select_related = ("warehouse", "supplier")
    date_hierarchy = "transacted_at"
    ordering = ("-transacted_at",)
    export_fields = (
        "id",
        "reference_no",
        "tx_type",
        "sku",
        "warehouse.code",
        "supplier.code",
        "quantity",
        "unit_cost",
        "transacted_at",
    )

    @admin.display(description="Type", ordering="tx_type")
    def tx_type_badge(self, obj: InventoryTransaction):
        return self.render_badge(obj.get_tx_type_display(), TX_TYPE_TONES.get(obj.tx_type, "neutral"))

    @admin.display(description="Unit Cost", ordering="unit_cost")
    def unit_cost_display(self, obj: InventoryTransaction) -> str:
        return f"₩{int(obj.unit_cost):,}"
