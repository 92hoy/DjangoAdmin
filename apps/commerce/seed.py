"""Demo data seeder registered by the Commerce domain app."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone


def seed_commerce_demo(actor) -> None:
    from apps.commerce.models import Category, Order, OrderItem, Product

    categories_data = [
        ("Electronics", "electronics", None, 1),
        ("Peripherals", "peripherals", "electronics", 2),
        ("Audio", "audio", "electronics", 3),
        ("Office Furniture", "office-furniture", None, 4),
        ("Accessories", "accessories", None, 5),
    ]
    cats: dict[str, Category] = {}
    for name, slug, parent_slug, order in categories_data:
        cat, _ = Category.all_objects.get_or_create(
            slug=slug,
            defaults={
                "name": name,
                "parent": cats.get(parent_slug) if parent_slug else None,
                "sort_order": order,
                "is_active": True,
                "created_by": actor,
                "updated_by": actor,
            },
        )
        cats[slug] = cat

    products_data = [
        ("ELC-KB-001", "Mechanical Keyboard Pro", "peripherals", Decimal("149000"), 85, Product.Status.ACTIVE),
        ("ELC-MS-002", "Ergonomic Wireless Mouse", "peripherals", Decimal("89000"), 42, Product.Status.ACTIVE),
        ("ELC-MN-003", "32-inch 4K IPS Monitor", "electronics", Decimal("549000"), 8, Product.Status.ACTIVE),
        ("AUD-HP-004", "Noise Cancelling Headphones", "audio", Decimal("329000"), 34, Product.Status.ACTIVE),
        ("AUD-SP-005", "Studio Monitor Speakers", "audio", Decimal("279000"), 6, Product.Status.ACTIVE),
        ("ELC-HB-006", "USB-C 10-in-1 Dock Hub", "accessories", Decimal("79000"), 120, Product.Status.ACTIVE),
        ("FUR-CH-007", "Mesh Ergonomic Office Chair", "office-furniture", Decimal("419000"), 15, Product.Status.ACTIVE),
        ("FUR-DK-008", "Dual-Motor Standing Desk", "office-furniture", Decimal("689000"), 4, Product.Status.ACTIVE),
        ("ACC-ST-009", "Aluminum Laptop Stand", "accessories", Decimal("45000"), 95, Product.Status.ACTIVE),
        ("ACC-WC-010", "4K Auto-Focus Webcam", "peripherals", Decimal("119000"), 0, Product.Status.OUT_OF_STOCK),
        ("ACC-MP-011", "Extended Felt Desk Mat", "accessories", Decimal("32000"), 64, Product.Status.DRAFT),
        ("ACC-CB-012", "Braided USB-C Cable 2m", "accessories", Decimal("19000"), 210, Product.Status.ACTIVE),
    ]
    products: list[Product] = []
    for sku, name, cat_slug, price, qty, status in products_data:
        prod, _ = Product.all_objects.get_or_create(
            sku=sku,
            defaults={
                "name": name,
                "category": cats[cat_slug],
                "price": price,
                "stock_quantity": qty,
                "status": status,
                "description": f"Sample catalog item: {name}",
                "created_by": actor,
                "updated_by": actor,
            },
        )
        products.append(prod)

    now = timezone.now()
    orders_data = [
        ("ORD-20261223-0001", "Jiwon Kim", "jiwon.kim@example.local", Order.Status.DELIVERED, 6, [(0, 1), (1, 1)]),
        ("ORD-20261223-0002", "Hyunwoo Lee", "hyunwoo@example.local", Order.Status.DELIVERED, 5, [(2, 1), (5, 1)]),
        ("ORD-20261223-0003", "Minji Park", "minji.park@example.local", Order.Status.SHIPPING, 4, [(3, 1), (11, 2)]),
        ("ORD-20261223-0004", "Seojun Choi", "seojun@example.local", Order.Status.SHIPPING, 3, [(6, 1)]),
        ("ORD-20261223-0005", "Yuna Jung", "yuna.jung@example.local", Order.Status.PAID, 2, [(7, 1), (8, 1)]),
        ("ORD-20261223-0006", "Doyoon Kang", "doyoon@example.local", Order.Status.PAID, 2, [(0, 2), (4, 1)]),
        ("ORD-20261223-0007", "Sumin Han", "sumin.han@example.local", Order.Status.PENDING, 1, [(1, 2), (5, 1)]),
        ("ORD-20261223-0008", "Taeho Yoon", "taeho@example.local", Order.Status.PENDING, 1, [(3, 1)]),
        ("ORD-20261223-0009", "Haeun Song", "haeun@example.local", Order.Status.DELIVERED, 7, [(2, 1), (6, 1)]),
        ("ORD-20261223-0010", "Jaewoo Lim", "jaewoo@example.local", Order.Status.CANCELLED, 8, [(9, 1)]),
    ]
    for order_no, name, email, status, days_ago, item_specs in orders_data:
        order, created = Order.all_objects.get_or_create(
            order_number=order_no,
            defaults={
                "customer_name": name,
                "customer_email": email,
                "status": status,
                "ordered_at": now - timedelta(days=days_ago),
                "created_by": actor,
                "updated_by": actor,
            },
        )
        if created:
            for prod_idx, qty in item_specs:
                product = products[prod_idx]
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    quantity=qty,
                    unit_price=product.price,
                )
            order.recalculate_total()
