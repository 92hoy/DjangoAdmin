"""Idempotent mock data seeder for local demos and screenshots.

Delegates domain seeding to `core.seed.demo_seed_registry` so `core/`
never imports any domain app directly.

IMPORTANT:
All accounts created by this command are LOCAL DEMO CREDENTIALS ONLY.
Never run `seed_demo` against a production database.
"""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import AdminAuditLog, SystemSetting
from core.seed import demo_seed_registry

DEMO_USERS = (
    ("admin", "admin@example.local", "admin1234!", True, True, "SuperAdmin"),
    ("ops_manager", "ops@example.local", "demo1234!", True, False, "OperationsManager"),
    ("auditor", "auditor@example.local", "demo1234!", True, False, "Auditor"),
)

SAMPLE_SETTINGS = (
    ("site.maintenance_mode", "false", SystemSetting.ValueType.BOOLEAN, "Toggle global maintenance banner", True),
    ("site.support_email", "ops@example.local", SystemSetting.ValueType.STRING, "Customer support email shown in UI", True),
    ("order.auto_cancel_hours", "48", SystemSetting.ValueType.INTEGER, "Cancel unpaid orders after N hours", False),
    ("export.max_rows", "50000", SystemSetting.ValueType.INTEGER, "Maximum rows allowed per CSV/JSON export", False),
    ("inventory.low_stock_threshold", "10", SystemSetting.ValueType.INTEGER, "SKU count triggering low-stock alerts", False),
    ("feature.flags", '{"bulk_export": true, "audit_diff_view": true}', SystemSetting.ValueType.JSON, "Feature toggle JSON map", False),
)


class Command(BaseCommand):
    help = "Populate idempotent demo data and local demo accounts for Portable Django Admin."

    def handle(self, *args, **options) -> None:
        call_command("sync_roles")

        user_model = get_user_model()
        admin_user = None

        for username, email, password, is_staff, is_super, group_name in DEMO_USERS:
            user, created = user_model.objects.get_or_create(
                username=username,
                defaults={"email": email, "is_staff": is_staff, "is_superuser": is_super},
            )
            if created:
                user.set_password(password)
                user.save()
            group = Group.objects.filter(name=group_name).first()
            if group:
                user.groups.add(group)
            if username == "admin":
                admin_user = user

        # Core settings
        for key, value, value_type, description, is_public in SAMPLE_SETTINGS:
            SystemSetting.objects.get_or_create(
                key=key,
                defaults={
                    "value": value,
                    "value_type": value_type,
                    "description": description,
                    "is_public": is_public,
                    "updated_by": admin_user,
                },
            )

        # Invoke all domain seeders registered via core.seed.demo_seed_registry
        executed = demo_seed_registry.run_all(admin_user)
        if executed:
            self.stdout.write(self.style.SUCCESS(f"Executed domain seeders: {', '.join(executed)}"))

        # Sample audit logs (only when table is sparse so re-runs stay clean)
        if AdminAuditLog.objects.count() < 6:
            now = timezone.now()
            samples = [
                (AdminAuditLog.Action.CREATE, "commerce", "product", "1", "[ELC-KB-001] Mechanical Keyboard Pro", {"sku": "ELC-KB-001", "price": "149000.00"}),
                (AdminAuditLog.Action.UPDATE, "commerce", "order", "3", "ORD-20261223-0003 (Minji Park)", {"status": {"before": "PAID", "after": "SHIPPING"}}),
                (AdminAuditLog.Action.CREATE, "erp", "inventorytransaction", "2", "TX-20261223-0002 (INBOUND ELC-KB-001 x 120)", {"quantity": 120, "warehouse": "WH-SEOUL"}),
                (AdminAuditLog.Action.UPDATE, "core", "systemsetting", "5", "inventory.low_stock_threshold (INTEGER)", {"value": {"before": "5", "after": "10"}}),
                (AdminAuditLog.Action.EXPORT, "commerce", "order", "", "CSV export (10 rows)", {"format": "csv", "filename": "commerce_order_export.csv"}),
                (AdminAuditLog.Action.SOFT_DELETE, "commerce", "product", "12", "[ACC-CBL-012] Legacy Micro-USB Cable", {"is_deleted": {"before": False, "after": True}}),
            ]
            for idx, (action, app_label, model_name, obj_id, obj_repr, changes) in enumerate(samples):
                log = AdminAuditLog.objects.create(
                    actor=admin_user,
                    actor_username="admin",
                    action=action,
                    app_label=app_label,
                    model_name=model_name,
                    object_id=obj_id,
                    object_repr=obj_repr,
                    changes=changes,
                    ip_address="127.0.0.1",
                    user_agent="Mozilla/5.0 (Seed Demo)",
                )
                AdminAuditLog.objects.filter(pk=log.pk).update(created_at=now - timedelta(minutes=idx * 18))

        self.stdout.write(self.style.SUCCESS("Demo data seeded successfully!"))
        self.stdout.write("Local demo accounts (DEV ONLY):")
        self.stdout.write("  - SuperAdmin:        admin / admin1234!")
        self.stdout.write("  - OperationsManager: ops_manager / demo1234!")
        self.stdout.write("  - Auditor:           auditor / demo1234!")
