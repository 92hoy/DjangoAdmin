"""Security test suite covering formula injection, IP allowlist, token auth, RBAC, XSS, throttling, and prod deploy checks."""

from __future__ import annotations

import os
import subprocess
import sys
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.commerce.models import Product
from core.models import AdminAuditLog
from core.services.export import export_queryset_to_csv, sanitize_csv_cell


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("=SUM(A1:A5)", "'=SUM(A1:A5)"),
        ("+cmd|' /C calc'!A0", "'+cmd|' /C calc'!A0"),
        ("-10+20", "'-10+20"),
        ("@SUM(1+1)", "'@SUM(1+1)"),
        ("\t=1+1", "'\t=1+1"),
        ("  =EVIL()", "'  =EVIL()"),
        ("Normal Product", "Normal Product"),
        (12345, 12345),
        (None, ""),
    ],
)
def test_csv_formula_injection_neutralized(raw, expected):
    assert sanitize_csv_cell(raw) == expected


@pytest.mark.django_db
def test_csv_export_escapes_formula_payload_end_to_end():
    Product.objects.create(
        sku="SEC-CSV-1",
        name="=HYPERLINK(\"http://evil.example\",\"click\")",
        price=Decimal("1000"),
        stock_quantity=5,
    )
    resp = export_queryset_to_csv(Product.objects.filter(sku="SEC-CSV-1"), ["sku", "name"])
    body = b"".join(resp.streaming_content).decode("utf-8")
    assert "'=HYPERLINK" in body


@pytest.mark.django_db
def test_admin_ip_allowlist_blocks_unauthorized_and_allows_cidr_and_health(settings):
    settings.ADMIN_ALLOWED_IPS = ["10.20.0.0/16", "203.0.113.5"]
    client = Client()

    # Unauthorized IP blocked on /admin/ and /api/v1/core/...
    resp_admin = client.get(reverse("admin:index"), REMOTE_ADDR="198.51.100.77")
    assert resp_admin.status_code == 403

    resp_api = client.get(reverse("dashboard-summary"), REMOTE_ADDR="198.51.100.77")
    assert resp_api.status_code == 403
    assert AdminAuditLog.objects.filter(action=AdminAuditLog.Action.SECURITY_BLOCK).count() == 2

    # Health check stays exempt for ALB / orchestrator probes
    resp_health = client.get(reverse("health-check"), REMOTE_ADDR="198.51.100.77")
    assert resp_health.status_code == 200

    # Allowed CIDR IP passes middleware (redirects to login when unauthenticated)
    resp_cidr = client.get(reverse("admin:index"), REMOTE_ADDR="10.20.42.9")
    assert resp_cidr.status_code in (200, 302)

    # X-Forwarded-For is client-controlled, so it is ignored unless a proxy is declared
    spoofed = {"HTTP_X_FORWARDED_FOR": "203.0.113.5", "REMOTE_ADDR": "198.51.100.77"}
    assert client.get(reverse("admin:index"), **spoofed).status_code == 403

    # Behind one proxy only the entry appended by that proxy counts
    settings.TRUSTED_PROXY_COUNT = 1
    spoofed["HTTP_X_FORWARDED_FOR"] = "203.0.113.5, 198.51.100.77"
    assert client.get(reverse("admin:index"), **spoofed).status_code == 403
    allowed = {"HTTP_X_FORWARDED_FOR": "1.2.3.4, 203.0.113.5:51234", "REMOTE_ADDR": "10.0.0.1"}
    assert client.get(reverse("admin:index"), **allowed).status_code in (200, 302)


@pytest.mark.django_db
def test_token_auth_staff_only_and_revoke_flow(staff_user, regular_user):
    cache.clear()
    client = APIClient()
    obtain_url = reverse("auth-token-obtain")
    revoke_url = reverse("auth-token-revoke")
    summary_url = reverse("dashboard-summary")

    # Wrong password -> 401 and audit log recorded without secret
    bad_resp = client.post(obtain_url, {"username": staff_user.username, "password": "wrong"}, format="json")
    assert bad_resp.status_code == 401

    # Non-staff user -> 403
    non_staff_resp = client.post(
        obtain_url,
        {"username": regular_user.username, "password": "test-password-123!"},
        format="json",
    )
    assert non_staff_resp.status_code == 403

    # Staff user -> 200 with token
    ok_resp = client.post(
        obtain_url,
        {"username": staff_user.username, "password": "test-password-123!"},
        format="json",
    )
    assert ok_resp.status_code == 200
    token_key = ok_resp.json()["token"]
    assert token_key

    # Raw token MUST NOT appear in AdminAuditLog
    token_logs = AdminAuditLog.objects.filter(action=AdminAuditLog.Action.AUTH_TOKEN)
    assert token_logs.exists()
    for log in token_logs:
        assert token_key not in str(log.changes)
        assert token_key not in log.object_repr

    # Token authenticates protected API
    auth_client = APIClient()
    auth_client.credentials(HTTP_AUTHORIZATION=f"Token {token_key}")
    assert auth_client.get(summary_url).status_code == 200

    # Revoke deletes token and blocks subsequent use
    assert auth_client.post(revoke_url).status_code == 200
    assert not Token.objects.filter(key=token_key).exists()
    assert auth_client.get(summary_url).status_code in (401, 403)


@pytest.mark.django_db
def test_audit_log_api_immutable_no_write_methods(staff_api_client):
    list_url = reverse("audit-log-list")
    assert staff_api_client.post(list_url, {"action": "CREATE"}, format="json").status_code == 405

    log = AdminAuditLog.objects.create(action=AdminAuditLog.Action.CREATE, app_label="core", model_name="test")
    detail_url = reverse("audit-log-detail", args=[log.pk])
    assert staff_api_client.put(detail_url, {}, format="json").status_code == 405
    assert staff_api_client.patch(detail_url, {}, format="json").status_code == 405
    assert staff_api_client.delete(detail_url).status_code == 405


@pytest.mark.django_db
def test_auditor_role_enforces_read_only_in_admin():
    call_command("sync_roles")
    user_model = get_user_model()
    auditor = user_model.objects.create_user(
        username="sec_auditor",
        password="audit-password-123!",
        is_staff=True,
        is_superuser=False,
    )
    auditor.groups.add(Group.objects.get(name="Auditor"))

    client = Client()
    client.force_login(auditor)

    # Can view changelists
    assert client.get(reverse("admin:commerce_product_changelist")).status_code == 200
    assert client.get(reverse("admin:core_adminauditlog_changelist")).status_code == 200

    # Cannot access add form for Product
    assert client.get(reverse("admin:commerce_product_add")).status_code == 403


@pytest.mark.django_db
def test_xss_payload_escaped_in_admin_html(admin_client):
    payload = "<script>alert('xss-test')</script>"
    Product.objects.create(
        sku="SEC-XSS-1",
        name=payload,
        price=Decimal("5000"),
        stock_quantity=10,
        status=Product.Status.ACTIVE,
    )
    resp = admin_client.get(reverse("admin:commerce_product_changelist"))
    html = resp.content.decode("utf-8")
    assert payload not in html
    assert "&lt;script&gt;alert(&#x27;xss-test&#x27;)&lt;/script&gt;" in html


@pytest.mark.django_db
def test_token_endpoint_rate_limiting_triggers_429(settings):
    cache.clear()
    client = APIClient()
    url = reverse("auth-token-obtain")
    # Default auth_token rate is 10/min -> 11th request must return 429
    statuses = [
        client.post(url, {"username": "nobody", "password": "bad"}, format="json").status_code
        for _ in range(12)
    ]
    assert 429 in statuses


def test_production_settings_deploy_check_zero_warnings():
    env = os.environ.copy()
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.production"
    env["DJANGO_SECRET_KEY"] = "P9x!kL7mN2qR4vW8zY1bC3dF5gH6jK0pS9uX2aE4wQ6tZ8mN3vB5cX7"
    env["DJANGO_ALLOWED_HOSTS"] = "admin.example.com"
    env["SECURE_SSL_REDIRECT"] = "True"
    env["ADMIN_ALLOWED_IPS"] = "10.0.0.0/8"

    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"Deploy check warnings/errors:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
