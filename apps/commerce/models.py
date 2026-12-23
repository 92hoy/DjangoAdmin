"""Commerce domain models (Categories, Products, Orders, OrderItems)."""

from __future__ import annotations

from decimal import Decimal

from django.db import models
from django.utils import timezone

from core.models import BaseDomainModel


class Category(BaseDomainModel):
    """Hierarchical product category."""

    name = models.CharField(max_length=120, verbose_name="Category Name")
    slug = models.SlugField(max_length=140, unique=True, verbose_name="Slug")
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
        verbose_name="Parent Category",
    )
    sort_order = models.PositiveIntegerField(default=0, verbose_name="Sort Order")
    is_active = models.BooleanField(default=True, db_index=True, verbose_name="Active")

    class Meta:
        verbose_name = "Category"
        verbose_name_plural = "Categories"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class Product(BaseDomainModel):
    """Sellable catalog SKU."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ACTIVE = "ACTIVE", "Active"
        OUT_OF_STOCK = "OUT_OF_STOCK", "Out of Stock"
        DISCONTINUED = "DISCONTINUED", "Discontinued"

    sku = models.CharField(max_length=64, unique=True, db_index=True, verbose_name="SKU")
    name = models.CharField(max_length=200, verbose_name="Product Name")
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
        verbose_name="Category",
    )
    price = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="Price (KRW)")
    stock_quantity = models.IntegerField(default=0, verbose_name="Stock Qty")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
        verbose_name="Status",
    )
    description = models.TextField(blank=True, verbose_name="Description")

    class Meta:
        verbose_name = "Product"
        verbose_name_plural = "Products"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.sku}] {self.name}"


class Order(BaseDomainModel):
    """Customer order header."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Payment"
        PAID = "PAID", "Paid"
        SHIPPING = "SHIPPING", "Shipping"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"

    order_number = models.CharField(max_length=64, unique=True, db_index=True, verbose_name="Order No.")
    customer_name = models.CharField(max_length=120, verbose_name="Customer Name")
    customer_email = models.EmailField(verbose_name="Customer Email")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name="Status",
    )
    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Total Amount",
    )
    ordered_at = models.DateTimeField(default=timezone.now, db_index=True, verbose_name="Ordered At")

    class Meta:
        verbose_name = "Order"
        verbose_name_plural = "Orders"
        ordering = ["-ordered_at"]

    def __str__(self) -> str:
        return f"{self.order_number} ({self.customer_name})"

    def recalculate_total(self, save: bool = True) -> Decimal:
        total = sum(
            (item.unit_price * item.quantity for item in self.items.all()),
            Decimal("0.00"),
        )
        self.total_amount = total
        if save:
            self.save(update_fields=["total_amount"])
        return total


class OrderItem(models.Model):
    """Line item belonging to an Order."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items", verbose_name="Order")
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="order_items",
        verbose_name="Product",
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="Quantity")
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="Unit Price")

    class Meta:
        verbose_name = "Order Item"
        verbose_name_plural = "Order Items"

    def __str__(self) -> str:
        return f"{self.product.sku} x {self.quantity}"

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity
