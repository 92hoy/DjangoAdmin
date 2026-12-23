"""Tests for core admin features: audit diffing, secret masking, export, soft-delete actions, immutability."""

import json

import pytest
from django.contrib.admin.sites import site as admin_site
from django.test import RequestFactory
from django.urls import reverse

from apps.commerce.models import Product
from core.models import AdminAuditLog
from core.services.audit import MASKED_VALUE, compute_model_diff


def test_compute_model_diff_masks_sensitive_fields():
    old = {"name": "alpha", "api_key": "old-secret", "password": "pw1", "unchanged": 1}
    new = {"name": "beta", "api_key": "new-secret", "password": "pw2", "unchanged": 1}

    diff = compute_model_diff(old, new)
    assert diff["name"] == {"before": "alpha", "after": "beta"}
    assert diff["api_key"] == {"before": MASKED_VALUE, "after": MASKED_VALUE}
    assert diff["password"] == {"before": MASKED_VALUE, "after": MASKED_VALUE}
    assert "unchanged" not in diff


@pytest.mark.django_db
def test_audit_log_admin_is_strictly_read_only(staff_user):
    request = RequestFactory().get("/admin/core/adminauditlog/")
    request.user = staff_user
    model_admin = admin_site._registry[AdminAuditLog]

    assert model_admin.has_add_permission(request) is False
    assert model_admin.has_change_permission(request) is False
    assert model_admin.has_delete_permission(request) is False


@pytest.mark.django_db
def test_admin_pages_render_ok(admin_client, sample_product, sample_order, sample_inventory_tx):
    urls = [
        reverse("admin:index"),
        reverse("admin:core_adminauditlog_changelist"),
        reverse("admin:core_systemsetting_changelist"),
        reverse("admin:commerce_product_changelist"),
        reverse("admin:commerce_order_changelist"),
        reverse("admin:erp_inventorytransaction_changelist"),
    ]
    for url in urls:
        resp = admin_client.get(url)
        assert resp.status_code == 200, f"Unexpected status {resp.status_code} for {url}"


@pytest.mark.django_db
def test_admin_export_csv_and_json_actions(admin_client, sample_product):
    url = reverse("admin:commerce_product_changelist")

    csv_resp = admin_client.post(
        url,
        {"action": "export_as_csv", "_selected_action": [str(sample_product.pk)]},
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp["Content-Type"]
    body = b"".join(csv_resp.streaming_content).decode("utf-8")
    assert body.startswith("\ufeff")  # UTF-8 BOM for Korean Excel
    assert "TEST-KB-001" in body

    json_resp = admin_client.post(
        url,
        {"action": "export_as_json", "_selected_action": [str(sample_product.pk)]},
    )
    assert json_resp.status_code == 200
    assert "application/json" in json_resp["Content-Type"]
    payload = json.loads(b"".join(json_resp.streaming_content).decode("utf-8"))
    assert len(payload) == 1
    assert payload[0]["sku"] == "TEST-KB-001"

    assert AdminAuditLog.objects.filter(action=AdminAuditLog.Action.EXPORT).count() == 2


@pytest.mark.django_db
def test_admin_soft_delete_and_restore_actions(admin_client, sample_product):
    url = reverse("admin:commerce_product_changelist")

    resp = admin_client.post(
        url,
        {"action": "soft_delete_selected", "_selected_action": [str(sample_product.pk)]},
        follow=True,
    )
    assert resp.status_code == 200
    assert Product.objects.count() == 0
    assert Product.all_objects.deleted().count() == 1
    assert AdminAuditLog.objects.filter(action=AdminAuditLog.Action.SOFT_DELETE).exists()

    restore_resp = admin_client.post(
        url,
        {"action": "restore_selected", "_selected_action": [str(sample_product.pk)]},
        follow=True,
    )
    assert restore_resp.status_code == 200
    assert Product.objects.count() == 1
    assert AdminAuditLog.objects.filter(action=AdminAuditLog.Action.RESTORE).exists()
