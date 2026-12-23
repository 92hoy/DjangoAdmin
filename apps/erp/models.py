"""ERP domain models (Suppliers, Warehouses, InventoryTransactions).

Design note for portability:
`InventoryTransaction.sku` intentionally uses a loose string identifier instead
of a ForeignKey to `apps.commerce.Product`. This keeps `apps/erp` 100% decoupled
from `apps/commerce` so either app can be mounted against separate databases or
removed independently.
"""

from __future__ import annotations

from decimal import Decimal

from django.db import models
from django.utils import timezone

from core.models import BaseDomainModel


class Supplier(BaseDomainModel):
    """External vendor / supplier master record."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"

    code = models.CharField(max_length=32, unique=True, db_index=True, verbose_name="Supplier Code")
    name = models.CharField(max_length=150, verbose_name="Supplier Name")
    contact_name = models.CharField(max_length=100, blank=True, verbose_name="Contact Person")
    contact_email = models.EmailField(blank=True, verbose_name="Contact Email")
    phone = models.CharField(max_length=40, blank=True, verbose_name="Phone")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
        verbose_name="Status",
    )

    class Meta:
        verbose_name = "Supplier"
        verbose_name_plural = "Suppliers"
        ordering = ["code"]

    def __str__(self) -> str:
        return f"[{self.code}] {self.name}"


class Warehouse(BaseDomainModel):
    """Physical fulfillment center or storage location."""

    code = models.CharField(max_length=32, unique=True, db_index=True, verbose_name="Warehouse Code")
    name = models.CharField(max_length=150, verbose_name="Warehouse Name")
    location = models.CharField(max_length=200, verbose_name="Location")
    capacity = models.PositiveIntegerField(default=1000, verbose_name="Pallet Capacity")
    is_active = models.BooleanField(default=True, db_index=True, verbose_name="Active")

    class Meta:
        verbose_name = "Warehouse"
        verbose_name_plural = "Warehouses"
        ordering = ["code"]

    def __str__(self) -> str:
        return f"[{self.code}] {self.name}"


class InventoryTransaction(BaseDomainModel):
    """Ledger entry recording stock inbound, outbound, or manual adjustments."""

    class TxType(models.TextChoices):
        INBOUND = "INBOUND", "Inbound"
        OUTBOUND = "OUTBOUND", "Outbound"
        ADJUSTMENT = "ADJUSTMENT", "Adjustment"

    reference_no = models.CharField(max_length=64, unique=True, db_index=True, verbose_name="Reference No.")
    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="transactions",
        verbose_name="Warehouse",
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
        verbose_name="Supplier",
    )
    # Intentionally decoupled from apps.commerce.Product
    sku = models.CharField(max_length=64, db_index=True, verbose_name="SKU")
    tx_type = models.CharField(
        max_length=20,
        choices=TxType.choices,
        db_index=True,
        verbose_name="Transaction Type",
    )
    quantity = models.IntegerField(verbose_name="Quantity")
    unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Unit Cost",
    )
    memo = models.TextField(blank=True, verbose_name="Memo")
    transacted_at = models.DateTimeField(default=timezone.now, db_index=True, verbose_name="Transacted At")

    class Meta:
        verbose_name = "Inventory Transaction"
        verbose_name_plural = "Inventory Transactions"
        ordering = ["-transacted_at"]

    def __str__(self) -> str:
        return f"{self.reference_no} ({self.tx_type} {self.sku} x {self.quantity})"
