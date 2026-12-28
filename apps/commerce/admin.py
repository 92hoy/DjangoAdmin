"""Commerce Django Admin registrations inheriting `BasePortableAdmin`."""

from __future__ import annotations

from django.contrib import admin, messages
from django.db.models import QuerySet
from unfold.admin import TabularInline

from apps.commerce.models import Category, Order, OrderItem, Product
from core.admin import BasePortableAdmin
from core.models import AdminAuditLog
from core.services.audit import record_audit_log

PRODUCT_STATUS_TONES = {
    Product.Status.DRAFT: "neutral",
    Product.Status.ACTIVE: "success",
    Product.Status.OUT_OF_STOCK: "danger",
    Product.Status.DISCONTINUED: "warning",
}

ORDER_STATUS_TONES = {
    Order.Status.PENDING: "warning",
    Order.Status.PAID: "info",
    Order.Status.SHIPPING: "info",
    Order.Status.DELIVERED: "success",
    Order.Status.CANCELLED: "danger",
}


@admin.register(Category)
class CategoryAdmin(BasePortableAdmin):
    sidebar_icon = "category"
    list_display = ("name", "slug", "parent", "sort_order", "active_badge", "updated_at")
    list_filter = ("is_active", "parent")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    list_select_related = ("parent",)
    ordering = ("sort_order", "name")
    export_fields = ("id", "name", "slug", "parent.name", "sort_order", "is_active")

    @admin.display(description="Active", ordering="is_active")
    def active_badge(self, obj: Category):
        return self.render_badge("Active" if obj.is_active else "Hidden", "success" if obj.is_active else "neutral")


@admin.register(Product)
class ProductAdmin(BasePortableAdmin):
    sidebar_icon = "inventory_2"
    list_display = ("sku", "name", "category", "price_display", "stock_display", "status_badge", "updated_at")
    list_filter = ("status", "category")
    search_fields = ("sku", "name", "description")
    list_select_related = ("category",)
    ordering = ("-created_at",)
    actions = (*BasePortableAdmin.actions, "mark_as_active", "mark_as_out_of_stock")
    export_fields = ("id", "sku", "name", "category.name", "price", "stock_quantity", "status", "created_at")

    @admin.display(description="Price", ordering="price")
    def price_display(self, obj: Product) -> str:
        return f"₩{int(obj.price):,}"

    @admin.display(description="Stock", ordering="stock_quantity")
    def stock_display(self, obj: Product):
        if obj.stock_quantity <= 10:
            return self.render_badge(f"{obj.stock_quantity:,} (Low)", "danger")
        return f"{obj.stock_quantity:,}"

    @admin.display(description="Status", ordering="status")
    def status_badge(self, obj: Product):
        return self.render_badge(obj.get_status_display(), PRODUCT_STATUS_TONES.get(obj.status, "neutral"))

    @admin.action(permissions=["change"], description="Mark selected products as Active")
    def mark_as_active(self, request, queryset: QuerySet) -> None:
        count = queryset.update(status=Product.Status.ACTIVE)
        record_audit_log(
            action=AdminAuditLog.Action.BULK_ACTION,
            app_label="commerce",
            model_name="product",
            object_repr=f"Marked {count} product(s) Active",
            changes={"status": Product.Status.ACTIVE, "count": count},
            actor=request.user,
        )
        self.message_user(request, f"{count} product(s) set to Active.", level=messages.SUCCESS)

    @admin.action(permissions=["change"], description="Mark selected products as Out of Stock")
    def mark_as_out_of_stock(self, request, queryset: QuerySet) -> None:
        count = queryset.update(status=Product.Status.OUT_OF_STOCK)
        record_audit_log(
            action=AdminAuditLog.Action.BULK_ACTION,
            app_label="commerce",
            model_name="product",
            object_repr=f"Marked {count} product(s) Out of Stock",
            changes={"status": Product.Status.OUT_OF_STOCK, "count": count},
            actor=request.user,
        )
        self.message_user(request, f"{count} product(s) set to Out of Stock.", level=messages.WARNING)


class OrderItemInline(TabularInline):
    model = OrderItem
    extra = 0
    autocomplete_fields = ("product",)
    fields = ("product", "quantity", "unit_price")


@admin.register(Order)
class OrderAdmin(BasePortableAdmin):
    sidebar_icon = "shopping_cart"
    list_display = (
        "order_number",
        "customer_name",
        "customer_email",
        "total_display",
        "status_badge",
        "ordered_at",
    )
    list_filter = ("status", "ordered_at")
    search_fields = ("order_number", "customer_name", "customer_email")
    date_hierarchy = "ordered_at"
    inlines = (OrderItemInline,)
    ordering = ("-ordered_at",)
    actions = (*BasePortableAdmin.actions, "mark_orders_shipping", "mark_orders_delivered")
    export_fields = ("id", "order_number", "customer_name", "customer_email", "status", "total_amount", "ordered_at")

    @admin.display(description="Total", ordering="total_amount")
    def total_display(self, obj: Order) -> str:
        return f"₩{int(obj.total_amount):,}"

    @admin.display(description="Status", ordering="status")
    def status_badge(self, obj: Order):
        return self.render_badge(obj.get_status_display(), ORDER_STATUS_TONES.get(obj.status, "neutral"))

    @admin.action(permissions=["change"], description="Mark selected orders as Shipping")
    def mark_orders_shipping(self, request, queryset: QuerySet) -> None:
        count = queryset.update(status=Order.Status.SHIPPING)
        record_audit_log(
            action=AdminAuditLog.Action.BULK_ACTION,
            app_label="commerce",
            model_name="order",
            object_repr=f"Marked {count} order(s) Shipping",
            changes={"status": Order.Status.SHIPPING, "count": count},
            actor=request.user,
        )
        self.message_user(request, f"{count} order(s) updated to Shipping.", level=messages.SUCCESS)

    @admin.action(permissions=["change"], description="Mark selected orders as Delivered")
    def mark_orders_delivered(self, request, queryset: QuerySet) -> None:
        count = queryset.update(status=Order.Status.DELIVERED)
        record_audit_log(
            action=AdminAuditLog.Action.BULK_ACTION,
            app_label="commerce",
            model_name="order",
            object_repr=f"Marked {count} order(s) Delivered",
            changes={"status": Order.Status.DELIVERED, "count": count},
            actor=request.user,
        )
        self.message_user(request, f"{count} order(s) updated to Delivered.", level=messages.SUCCESS)
