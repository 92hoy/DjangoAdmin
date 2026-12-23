"""REST API tests covering health check, RBAC enforcement, CRUD audit logging, and OpenAPI schema."""

import pytest
from django.urls import reverse

from core.models import AdminAuditLog


@pytest.mark.django_db
def test_health_check_is_public(api_client):
    resp = api_client.get(reverse("health-check"))
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected", "cache": "ok"}


@pytest.mark.django_db
def test_admin_apis_require_staff_auth(api_client, regular_user):
    protected_url = reverse("dashboard-summary")

    # Anonymous rejected
    assert api_client.get(protected_url).status_code in (401, 403)

    # Non-staff user rejected
    api_client.force_authenticate(user=regular_user)
    assert api_client.get(protected_url).status_code == 403


@pytest.mark.django_db
def test_dashboard_summary_and_schema(staff_api_client, sample_product, sample_order, sample_inventory_tx):
    summary = staff_api_client.get(reverse("dashboard-summary"))
    assert summary.status_code == 200
    data = summary.json()
    assert len(data["kpis"]) >= 5
    assert len(data["charts"]) >= 2
    assert "default_db" in data["system_status"]

    schema = staff_api_client.get(reverse("schema"))
    assert schema.status_code == 200


@pytest.mark.django_db
def test_system_setting_crud_records_audit_logs(staff_api_client):
    list_url = reverse("system-setting-list")
    create_resp = staff_api_client.post(
        list_url,
        {
            "key": "api.test_flag",
            "value": "true",
            "value_type": "BOOLEAN",
            "description": "Created from API test",
            "is_public": True,
        },
        format="json",
    )
    assert create_resp.status_code == 201
    pk = create_resp.json()["id"]

    patch_resp = staff_api_client.patch(
        reverse("system-setting-detail", args=[pk]),
        {"value": "false"},
        format="json",
    )
    assert patch_resp.status_code == 200

    delete_resp = staff_api_client.delete(reverse("system-setting-detail", args=[pk]))
    assert delete_resp.status_code == 204

    actions = list(
        AdminAuditLog.objects.filter(app_label="core", model_name="systemsetting")
        .order_by("created_at")
        .values_list("action", flat=True)
    )
    assert actions == [
        AdminAuditLog.Action.CREATE,
        AdminAuditLog.Action.UPDATE,
        AdminAuditLog.Action.DELETE,
    ]


@pytest.mark.django_db
def test_commerce_and_erp_api_endpoints(staff_api_client, sample_product, sample_order, sample_inventory_tx):
    for name in (
        "commerce-category-list",
        "commerce-product-list",
        "commerce-order-list",
        "erp-supplier-list",
        "erp-warehouse-list",
        "erp-inventory-tx-list",
        "audit-log-list",
    ):
        resp = staff_api_client.get(reverse(name))
        assert resp.status_code == 200, f"{name} returned {resp.status_code}"
