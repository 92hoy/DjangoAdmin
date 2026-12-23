"""Stability and operational resilience tests."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.commerce.models import Product
from core.models import AdminAuditLog, SystemSetting
from core.services.export import export_queryset_to_csv


@pytest.mark.django_db
def test_streaming_export_handles_large_batch_and_respects_max_rows():
    items = [
        Product(
            sku=f"BULK-{i:04d}",
            name=f"Bulk Item {i}",
            price=Decimal("1000"),
            stock_quantity=i,
        )
        for i in range(250)
    ]
    Product.objects.bulk_create(items)

    qs = Product.objects.filter(sku__startswith="BULK-").order_by("sku")

    capped_resp = export_queryset_to_csv(qs, ["sku", "name"], max_rows=100)
    capped_lines = b"".join(capped_resp.streaming_content).decode("utf-8").strip().splitlines()
    assert len(capped_lines) == 101  # 1 header + 100 rows

    full_resp = export_queryset_to_csv(qs, ["sku", "name"], max_rows=500)
    full_lines = b"".join(full_resp.streaming_content).decode("utf-8").strip().splitlines()
    assert len(full_lines) == 251  # 1 header + 250 rows


@pytest.mark.django_db
def test_system_setting_cache_invalidation_on_save_and_delete(django_assert_num_queries):
    cache.clear()
    setting = SystemSetting.objects.create(
        key="cache.test.limit",
        value="10",
        value_type=SystemSetting.ValueType.INTEGER,
    )

    # First read hits DB and populates cache
    with django_assert_num_queries(1):
        assert SystemSetting.get_value("cache.test.limit") == 10

    # Second read served strictly from cache (0 DB queries)
    with django_assert_num_queries(0):
        assert SystemSetting.get_value("cache.test.limit") == 10

    # Save invalidates cache
    setting.value = "25"
    setting.save()
    assert SystemSetting.get_value("cache.test.limit") == 25

    # Delete invalidates cache
    setting.delete()
    assert SystemSetting.get_value("cache.test.limit", default=-1) == -1


@pytest.mark.django_db
def test_request_id_header_generated_and_preserved(api_client):
    health_url = reverse("health-check")

    resp_auto = api_client.get(health_url)
    assert resp_auto.status_code == 200
    assert resp_auto["X-Request-ID"]
    assert len(resp_auto["X-Request-ID"]) == 16

    resp_custom = api_client.get(health_url, HTTP_X_REQUEST_ID="req-trace-abc-123")
    assert resp_custom["X-Request-ID"] == "req-trace-abc-123"

    # Malicious / invalid header is replaced safely
    resp_invalid = api_client.get(health_url, HTTP_X_REQUEST_ID="bad\r\nheader!")
    assert resp_invalid["X-Request-ID"] != "bad\r\nheader!"


@pytest.mark.django_db
def test_prune_audit_logs_dry_run_and_execute():
    old_log = AdminAuditLog.objects.create(action=AdminAuditLog.Action.CREATE, app_label="core", model_name="old")
    new_log = AdminAuditLog.objects.create(action=AdminAuditLog.Action.CREATE, app_label="core", model_name="new")
    AdminAuditLog.objects.filter(pk=old_log.pk).update(created_at=timezone.now() - timedelta(days=120))

    dry_out = StringIO()
    call_command("prune_audit_logs", "--days", "90", "--dry-run", stdout=dry_out)
    assert "1 audit log(s)" in dry_out.getvalue()
    assert AdminAuditLog.objects.count() == 2

    exec_out = StringIO()
    call_command("prune_audit_logs", "--days", "90", stdout=exec_out)
    assert "Pruned 1" in exec_out.getvalue()
    assert AdminAuditLog.objects.filter(pk=new_log.pk).exists()
    assert not AdminAuditLog.objects.filter(pk=old_log.pk).exists()


@pytest.mark.django_db
def test_seed_demo_repeated_idempotency():
    call_command("seed_demo", stdout=StringIO())
    first_product_count = Product.all_objects.count()
    first_setting_count = SystemSetting.objects.count()

    call_command("seed_demo", stdout=StringIO())
    assert Product.all_objects.count() == first_product_count
    assert SystemSetting.objects.count() == first_setting_count


@pytest.mark.django_db
def test_health_check_reports_db_and_cache_status(api_client):
    resp = api_client.get(reverse("health-check"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["cache"] == "ok"
