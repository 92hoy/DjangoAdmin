"""Dashboard KPI and chart providers registered by the Commerce domain app."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Count, Sum
from django.urls import reverse

from core.admin.site import dashboard_registry


def _commerce_kpis() -> list[dict[str, Any]]:
    from apps.commerce.models import Order, Product

    active_products = Product.objects.filter(status=Product.Status.ACTIVE).count()
    low_stock = Product.objects.filter(stock_quantity__lte=10, status=Product.Status.ACTIVE).count()
    pending_orders = Order.objects.filter(status__in=[Order.Status.PENDING, Order.Status.PAID]).count()
    revenue = (
        Order.objects.exclude(status=Order.Status.CANCELLED).aggregate(total=Sum("total_amount"))["total"]
        or Decimal("0")
    )

    return [
        {
            "title": "Active Products",
            "value": f"{active_products:,}",
            "subtitle": f"{low_stock} low-stock alert(s)",
            "badge": "COMMERCE",
            "tone": "success",
            "icon": "inventory_2",
            "url": reverse("admin:commerce_product_changelist"),
            "permission": "commerce.view_product",
        },
        {
            "title": "Orders To Fulfill",
            "value": f"{pending_orders:,}",
            "subtitle": "Pending & Paid orders",
            "badge": "COMMERCE",
            "tone": "warning" if pending_orders > 0 else "success",
            "icon": "shopping_cart",
            "url": reverse("admin:commerce_order_changelist"),
            "permission": "commerce.view_order",
        },
        {
            "title": "Gross Order Volume",
            "value": f"₩{int(revenue):,}",
            "subtitle": "Excludes cancelled orders",
            "badge": "REVENUE",
            "tone": "info",
            "icon": "payments",
            "url": reverse("admin:commerce_order_changelist"),
            "permission": "commerce.view_order",
        },
    ]


def _commerce_charts() -> list[dict[str, Any]]:
    from apps.commerce.models import Order

    status_counts = {
        row["status"]: row["count"]
        for row in Order.objects.values("status").annotate(count=Count("id"))
    }
    ordered_statuses = [
        (Order.Status.PENDING, "Pending"),
        (Order.Status.PAID, "Paid"),
        (Order.Status.SHIPPING, "Shipping"),
        (Order.Status.DELIVERED, "Delivered"),
        (Order.Status.CANCELLED, "Cancelled"),
    ]
    return [
        {
            "id": "commerce-order-status",
            "title": "Orders by Status",
            "type": "doughnut",
            "permission": "commerce.view_order",
            "labels": [label for _, label in ordered_statuses],
            "datasets": [
                {
                    "label": "Orders",
                    "data": [status_counts.get(code, 0) for code, _ in ordered_statuses],
                    "backgroundColor": [
                        "#f59e0b",
                        "#3b82f6",
                        "#8b5cf6",
                        "#10b981",
                        "#ef4444",
                    ],
                }
            ],
        }
    ]


def register_commerce_widgets() -> None:
    dashboard_registry.register_kpi("commerce_metrics", _commerce_kpis)
    dashboard_registry.register_chart("commerce_charts", _commerce_charts)
