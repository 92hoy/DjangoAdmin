"""Dashboard KPI and chart providers registered by the ERP domain app."""

from __future__ import annotations

from typing import Any

from django.db.models import Sum
from django.urls import reverse

from core.admin.site import dashboard_registry


def _erp_kpis() -> list[dict[str, Any]]:
    from apps.erp.models import Supplier, Warehouse

    active_suppliers = Supplier.objects.filter(status=Supplier.Status.ACTIVE).count()
    active_warehouses = Warehouse.objects.filter(is_active=True).count()
    return [
        {
            "title": "Active Suppliers",
            "value": f"{active_suppliers:,}",
            "subtitle": "Approved vendor partners",
            "badge": "ERP",
            "tone": "success",
            "icon": "local_shipping",
            "url": reverse("admin:erp_supplier_changelist"),
            "permission": "erp.view_supplier",
        },
        {
            "title": "Fulfillment Warehouses",
            "value": f"{active_warehouses:,}",
            "subtitle": "Operational hubs",
            "badge": "ERP",
            "tone": "info",
            "icon": "warehouse",
            "url": reverse("admin:erp_warehouse_changelist"),
            "permission": "erp.view_warehouse",
        },
    ]


def _erp_charts() -> list[dict[str, Any]]:
    from apps.erp.models import InventoryTransaction

    totals = {
        row["tx_type"]: row["total"] or 0
        for row in InventoryTransaction.objects.values("tx_type").annotate(total=Sum("quantity"))
    }
    return [
        {
            "id": "erp-inventory-flow",
            "title": "Inventory Volume by Type",
            "type": "bar",
            "permission": "erp.view_inventorytransaction",
            "labels": ["Inbound", "Outbound", "Adjustment"],
            "datasets": [
                {
                    "label": "Units",
                    "data": [
                        abs(totals.get(InventoryTransaction.TxType.INBOUND, 0)),
                        abs(totals.get(InventoryTransaction.TxType.OUTBOUND, 0)),
                        abs(totals.get(InventoryTransaction.TxType.ADJUSTMENT, 0)),
                    ],
                    "backgroundColor": ["#10b981", "#f97316", "#6366f1"],
                    "borderRadius": 8,
                }
            ],
        }
    ]


def register_erp_widgets() -> None:
    dashboard_registry.register_kpi("erp_metrics", _erp_kpis)
    dashboard_registry.register_chart("erp_charts", _erp_charts)
