"""Tests for RBAC sync_roles command, DomainDatabaseRouter, and check_portability."""

from io import StringIO

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command

from apps.commerce.models import Product
from config.db_routers import DomainDatabaseRouter
from core.models import AdminAuditLog
from core.rbac import ROLE_PRESETS


@pytest.mark.django_db
def test_sync_roles_is_idempotent():
    out1 = StringIO()
    call_command("sync_roles", stdout=out1)
    expected_names = {p.name for p in ROLE_PRESETS}
    assert expected_names.issubset(set(Group.objects.values_list("name", flat=True)))

    first_counts = {g.name: g.permissions.count() for g in Group.objects.filter(name__in=expected_names)}
    assert first_counts["SuperAdmin"] > 0
    assert first_counts["Auditor"] > 0
    assert first_counts["SuperAdmin"] > first_counts["Auditor"]

    # Re-run to confirm idempotency
    call_command("sync_roles", stdout=StringIO())
    second_counts = {g.name: g.permissions.count() for g in Group.objects.filter(name__in=expected_names)}
    assert first_counts == second_counts


def test_domain_database_router_protects_legacy_db(settings):
    router = DomainDatabaseRouter()
    settings.DATABASES = {
        **settings.DATABASES,
        "legacy": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"},
    }
    settings.LEGACY_DB_APPS = ["commerce"]
    settings.LEGACY_DB_ALLOW_MIGRATE = False

    assert router.db_for_read(Product) == "legacy"
    assert router.db_for_write(Product) == "legacy"
    assert router.db_for_read(AdminAuditLog) == "default"
    assert router.db_for_write(AdminAuditLog) == "default"

    # Cross-DB relations disallowed
    assert router.allow_relation(Product(), AdminAuditLog()) is False

    # Migrations blocked on legacy DB when lock is False
    assert router.allow_migrate("legacy", "commerce") is False
    assert router.allow_migrate("default", "commerce") is False

    # When explicitly unlocked, only legacy apps may migrate on legacy DB
    settings.LEGACY_DB_ALLOW_MIGRATE = True
    assert router.allow_migrate("legacy", "commerce") is True
    assert router.allow_migrate("legacy", "core") is False


def test_check_portability_passes(settings):
    settings.SECRET_KEY = "test-strong-secret-key-" + "x" * 40
    out = StringIO()
    call_command("check_portability", stdout=out)
    assert "All portability checks passed!" in out.getvalue()
