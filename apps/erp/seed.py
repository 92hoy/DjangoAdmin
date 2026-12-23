"""Demo data seeder registered by the ERP domain app."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone


def seed_erp_demo(actor) -> None:
    from apps.erp.models import InventoryTransaction, Supplier, Warehouse

    suppliers_data = [
        ("SUP-001", "Hansol Components", "Daehyun Seo", "sales@hansol-comp.local", "02-555-0101", Supplier.Status.ACTIVE),
        ("SUP-002", "K-Audio Manufacturing", "Jiyeon Moon", "orders@kaudio.local", "031-555-0192", Supplier.Status.ACTIVE),
        ("SUP-003", "Seoul Ergo Works", "Minseok Oh", "biz@seoulergo.local", "02-555-0148", Supplier.Status.ACTIVE),
        ("SUP-004", "Pacific Cables Ltd", "Subin Bae", "export@paccables.local", "051-555-0177", Supplier.Status.ACTIVE),
        ("SUP-005", "Legacy Optics Co", "Hojin Ryu", "support@legacyopt.local", "032-555-0115", Supplier.Status.SUSPENDED),
    ]
    suppliers: dict[str, Supplier] = {}
    for code, name, contact, email, phone, status in suppliers_data:
        sup, _ = Supplier.all_objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "contact_name": contact,
                "contact_email": email,
                "phone": phone,
                "status": status,
                "created_by": actor,
                "updated_by": actor,
            },
        )
        suppliers[code] = sup

    warehouses_data = [
        ("WH-SEOUL", "Seoul Gangnam Hub", "Seoul, Gangnam-gu", 2500, True),
        ("WH-INCHEON", "Incheon Port Logistics", "Incheon, Yeonsu-gu", 8000, True),
        ("WH-BUSAN", "Busan South Depot", "Busan, Gangseo-gu", 4500, True),
    ]
    warehouses: dict[str, Warehouse] = {}
    for code, name, location, capacity, active in warehouses_data:
        wh, _ = Warehouse.all_objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "location": location,
                "capacity": capacity,
                "is_active": active,
                "created_by": actor,
                "updated_by": actor,
            },
        )
        warehouses[code] = wh

    now = timezone.now()
    tx_data = [
        ("TX-20261223-0001", "WH-INCHEON", "SUP-001", "ELC-KB-001", InventoryTransaction.TxType.INBOUND, 150, Decimal("78000")),
        ("TX-20261223-0002", "WH-SEOUL", "SUP-001", "ELC-MS-002", InventoryTransaction.TxType.INBOUND, 80, Decimal("44000")),
        ("TX-20261223-0003", "WH-INCHEON", "SUP-002", "AUD-HP-004", InventoryTransaction.TxType.INBOUND, 60, Decimal("182000")),
        ("TX-20261223-0004", "WH-BUSAN", "SUP-003", "FUR-CH-007", InventoryTransaction.TxType.INBOUND, 35, Decimal("245000")),
        ("TX-20261223-0005", "WH-SEOUL", "SUP-004", "ACC-CB-012", InventoryTransaction.TxType.INBOUND, 300, Decimal("6500")),
        ("TX-20261223-0006", "WH-SEOUL", None, "ELC-KB-001", InventoryTransaction.TxType.OUTBOUND, -65, Decimal("78000")),
        ("TX-20261223-0007", "WH-INCHEON", None, "AUD-HP-004", InventoryTransaction.TxType.OUTBOUND, -26, Decimal("182000")),
        ("TX-20261223-0008", "WH-BUSAN", None, "FUR-CH-007", InventoryTransaction.TxType.OUTBOUND, -20, Decimal("245000")),
        ("TX-20261223-0009", "WH-SEOUL", None, "ELC-MS-002", InventoryTransaction.TxType.OUTBOUND, -38, Decimal("44000")),
        ("TX-20261223-0010", "WH-INCHEON", None, "ELC-MN-003", InventoryTransaction.TxType.ADJUSTMENT, -2, Decimal("320000")),
        ("TX-20261223-0011", "WH-SEOUL", None, "ACC-CB-012", InventoryTransaction.TxType.OUTBOUND, -90, Decimal("6500")),
        ("TX-20261223-0012", "WH-INCHEON", "SUP-002", "AUD-SP-005", InventoryTransaction.TxType.INBOUND, 20, Decimal("145000")),
        ("TX-20261223-0013", "WH-INCHEON", None, "AUD-SP-005", InventoryTransaction.TxType.OUTBOUND, -14, Decimal("145000")),
        ("TX-20261223-0014", "WH-BUSAN", "SUP-003", "FUR-DK-008", InventoryTransaction.TxType.INBOUND, 12, Decimal("410000")),
        ("TX-20261223-0015", "WH-BUSAN", None, "FUR-DK-008", InventoryTransaction.TxType.ADJUSTMENT, -8, Decimal("410000")),
    ]
    for idx, (ref, wh_code, sup_code, sku, tx_type, qty, cost) in enumerate(tx_data):
        InventoryTransaction.all_objects.get_or_create(
            reference_no=ref,
            defaults={
                "warehouse": warehouses[wh_code],
                "supplier": suppliers[sup_code] if sup_code else None,
                "sku": sku,
                "tx_type": tx_type,
                "quantity": qty,
                "unit_cost": cost,
                "memo": f"Seeded {tx_type.lower()} movement for {sku}",
                "transacted_at": now - timedelta(hours=idx * 10),
                "created_by": actor,
                "updated_by": actor,
            },
        )
