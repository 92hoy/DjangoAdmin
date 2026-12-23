"""Shared pytest fixtures for Portable Django Admin tests."""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from rest_framework.test import APIClient

from apps.commerce.models import Category, Order, OrderItem, Product
from apps.erp.models import InventoryTransaction, Supplier, Warehouse


@pytest.fixture
def staff_user(db):
    user_model = get_user_model()
    return user_model.objects.create_user(
        username="staff_tester",
        email="staff@example.local",
        password="test-password-123!",
        is_staff=True,
        is_superuser=True,
    )


@pytest.fixture
def regular_user(db):
    user_model = get_user_model()
    return user_model.objects.create_user(
        username="normal_user",
        email="user@example.local",
        password="test-password-123!",
        is_staff=False,
    )


@pytest.fixture
def admin_client(staff_user) -> Client:
    client = Client()
    client.force_login(staff_user)
    return client


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def staff_api_client(staff_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=staff_user)
    return client


@pytest.fixture
def sample_product(db, staff_user) -> Product:
    cat = Category.objects.create(name="Keyboards", slug="keyboards", created_by=staff_user)
    return Product.objects.create(
        sku="TEST-KB-001",
        name="Test Mechanical Keyboard",
        category=cat,
        price=Decimal("129000.00"),
        stock_quantity=25,
        status=Product.Status.ACTIVE,
        created_by=staff_user,
    )


@pytest.fixture
def sample_order(db, sample_product, staff_user) -> Order:
    order = Order.objects.create(
        order_number="ORD-TEST-0001",
        customer_name="Tester Kim",
        customer_email="tester@example.local",
        status=Order.Status.PAID,
        created_by=staff_user,
    )
    OrderItem.objects.create(
        order=order,
        product=sample_product,
        quantity=2,
        unit_price=sample_product.price,
    )
    order.recalculate_total()
    return order


@pytest.fixture
def sample_inventory_tx(db, staff_user) -> InventoryTransaction:
    supplier = Supplier.objects.create(code="SUP-T1", name="Test Supplier", created_by=staff_user)
    warehouse = Warehouse.objects.create(code="WH-T1", name="Test Warehouse", location="Seoul", created_by=staff_user)
    return InventoryTransaction.objects.create(
        reference_no="TX-TEST-001",
        warehouse=warehouse,
        supplier=supplier,
        sku="TEST-KB-001",
        tx_type=InventoryTransaction.TxType.INBOUND,
        quantity=50,
        unit_cost=Decimal("60000.00"),
        created_by=staff_user,
    )
