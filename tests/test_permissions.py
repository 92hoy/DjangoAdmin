"""Role permissions must hold equally in the API, admin actions, and dashboard."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from rest_framework.test import APIClient

from apps.commerce.models import Product
from core.models import AdminAuditLog, SystemSetting


@pytest.fixture
def user_with_role(db):
    call_command("sync_roles", verbosity=0)

    def make(role: str | None):
        user = get_user_model().objects.create_user(f"user_{role}", password="x", is_staff=True)
        if role:
            user.groups.add(Group.objects.get(name=role))
        return user

    return make


def _api(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.mark.parametrize("role", ["Auditor", "CSViewer"])
def test_read_only_roles_cannot_write_through_api(user_with_role, sample_product, role):
    api = _api(user_with_role(role))
    detail = reverse("commerce-product-detail", args=[sample_product.pk])

    assert api.get(detail).status_code == 200
    assert api.patch(detail, {"price": "1"}, format="json").status_code == 403
    assert api.delete(detail).status_code == 403
    payload = {"key": "x", "value": "1"}
    assert api.post(reverse("system-setting-list"), payload, format="json").status_code == 403


def test_api_read_access_follows_view_permission(user_with_role):
    cs_viewer = _api(user_with_role("CSViewer"))
    assert cs_viewer.get(reverse("audit-log-list")).status_code == 403
    assert cs_viewer.get(reverse("system-setting-list")).status_code == 403
    assert _api(user_with_role("Auditor")).get(reverse("audit-log-list")).status_code == 200


def test_catalog_editor_edits_commerce_but_only_reads_erp(user_with_role, sample_product, sample_inventory_tx):
    api = _api(user_with_role("CatalogEditor"))
    product = reverse("commerce-product-detail", args=[sample_product.pk])
    supplier = reverse("erp-supplier-detail", args=[sample_inventory_tx.supplier_id])
    assert api.patch(product, {"price": "1000"}, format="json").status_code == 200
    assert api.delete(product).status_code == 403
    assert api.get(supplier).status_code == 200
    assert api.patch(supplier, {"name": "x"}, format="json").status_code == 403


@pytest.mark.parametrize("action", ["soft_delete_selected", "restore_selected", "mark_as_out_of_stock"])
def test_read_only_role_cannot_run_bulk_actions(user_with_role, sample_product, action):
    client = Client()
    client.force_login(user_with_role("Auditor"))
    client.post(
        reverse("admin:commerce_product_changelist"),
        {"action": action, "_selected_action": [sample_product.pk]},
    )
    product = Product.all_objects.get(pk=sample_product.pk)
    assert product.status == Product.Status.ACTIVE
    assert product.is_deleted is False


def test_dashboard_hides_data_without_permission(user_with_role, sample_order):
    AdminAuditLog.objects.create(action="CREATE", app_label="x", model_name="y", object_repr="AUDIT-ROW")

    def dashboard(user) -> str:
        client = Client()
        client.force_login(user)
        return client.get(reverse("admin:index")).content.decode()

    nobody = dashboard(user_with_role(None))
    assert "AUDIT-ROW" not in nobody
    assert "Gross Order Volume" not in nobody
    assert "Audit Logs" not in nobody  # sidebar entry

    auditor = dashboard(user_with_role("Auditor"))
    assert "AUDIT-ROW" in auditor
    assert "Gross Order Volume" in auditor


def test_change_form_delete_moves_to_trash(admin_client, sample_product, sample_order):
    # sample_order references the product through a PROTECT foreign key
    url = reverse("admin:commerce_product_delete", args=[sample_product.pk])
    assert admin_client.post(url, {"post": "yes"}).status_code == 302
    assert Product.all_objects.get(pk=sample_product.pk).is_deleted is True
    assert AdminAuditLog.objects.filter(action="SOFT_DELETE", object_id=str(sample_product.pk)).exists()
    assert not AdminAuditLog.objects.filter(action="DELETE").exists()


def test_instance_delete_is_soft_and_hard_delete_is_explicit(sample_product):
    sample_product.delete()
    assert Product.all_objects.filter(pk=sample_product.pk).exists()
    sample_product.hard_delete()
    assert not Product.all_objects.filter(pk=sample_product.pk).exists()


SECRET = "sk-live-very-secret"


@pytest.mark.parametrize("fields", [{"key": "payment_api_key"}, {"key": "erp.endpoint", "is_secret": "on"}])
def test_secret_setting_never_leaves_the_server(admin_client, staff_api_client, user_with_role, fields):
    add = {"value": SECRET, "value_type": "STRING", "description": "", **fields}
    assert admin_client.post(reverse("admin:core_systemsetting_add"), add).status_code == 302
    setting = SystemSetting.objects.get()
    change_url = reverse("admin:core_systemsetting_change", args=[setting.pk])
    changelist = reverse("admin:core_systemsetting_changelist")
    api_url = reverse("system-setting-detail", args=[setting.pk])

    # Saving the form or API payload with the mask keeps the stored value
    assert admin_client.post(change_url, {**add, "value": "***MASKED***"}).status_code == 302
    assert staff_api_client.patch(api_url, {"value": "***MASKED***"}, format="json").status_code == 200
    setting.refresh_from_db()
    assert setting.value == SECRET
    assert SystemSetting.get_value(setting.key) == SECRET

    # The value cannot be revealed by relabelling the setting
    exposed = {"key": "plain", "is_secret": False}
    assert staff_api_client.patch(api_url, exposed, format="json").status_code == 400
    relabelled = {"key": "plain", "value": "***MASKED***", "value_type": "STRING", "description": ""}
    assert admin_client.post(change_url, relabelled).status_code == 200

    auditor = Client()
    auditor.force_login(user_with_role("Auditor"))
    export = {"action": "export_as_csv", "_selected_action": [setting.pk]}
    outputs = [
        admin_client.get(change_url).content,
        admin_client.get(changelist).content,
        auditor.get(change_url).content,
        staff_api_client.get(api_url).content,
        b"".join(auditor.post(changelist, export).streaming_content),
        str(list(AdminAuditLog.objects.values_list("changes", flat=True))).encode(),
    ]
    assert all(SECRET.encode() not in output for output in outputs)
