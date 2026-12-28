"""Pluggable Dashboard Registry and Unfold dashboard callback.

Domain apps register KPI cards and Chart.js datasets at startup via
`dashboard_registry.register_kpi(...)` and `dashboard_registry.register_chart(...)`.
`core` never imports any domain app directly, keeping the architecture fully decoupled.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from django.apps import apps
from django.conf import settings
from django.db import connections
from django.urls import reverse

from core.domains import get_domain_app_labels
from core.models import AdminAuditLog, SystemSetting

logger = logging.getLogger(__name__)

KPIProvider = Callable[[], list[dict[str, Any]]]
ChartProvider = Callable[[], list[dict[str, Any]]]


def _visible_to(user: Any, widgets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop widgets whose optional `permission` the user lacks, and strip that key."""
    return [
        {k: v for k, v in widget.items() if k != "permission"}
        for widget in widgets
        if not widget.get("permission") or user.has_perm(widget["permission"])
    ]


class DashboardRegistry:
    """Singleton registry collecting KPI cards and charts from installed apps.

    A widget may carry `"permission": "app.view_model"`. Widgets without it are shown
    to every staff user, so set it on anything that reveals business data.
    """

    def __init__(self) -> None:
        self._kpi_providers: list[tuple[str, KPIProvider]] = []
        self._chart_providers: list[tuple[str, ChartProvider]] = []

    def register_kpi(self, key: str, provider: KPIProvider) -> None:
        """Register (or replace) a KPI provider under a unique key."""
        self._kpi_providers = [(k, fn) for k, fn in self._kpi_providers if k != key]
        self._kpi_providers.append((key, provider))

    def register_chart(self, key: str, provider: ChartProvider) -> None:
        """Register (or replace) a chart provider under a unique key."""
        self._chart_providers = [(k, fn) for k, fn in self._chart_providers if k != key]
        self._chart_providers.append((key, provider))

    def collect_kpis(self, user: Any) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for key, provider in self._kpi_providers:
            try:
                results.extend(_visible_to(user, provider() or []))
            except Exception:
                logger.exception("Dashboard KPI provider '%s' failed", key)
        return results

    def collect_charts(self, user: Any) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for key, provider in self._chart_providers:
            try:
                results.extend(_visible_to(user, provider() or []))
            except Exception:
                logger.exception("Dashboard chart provider '%s' failed", key)
        return results


dashboard_registry = DashboardRegistry()


def _user_changelist_url(user_model) -> str:
    from django.contrib import admin

    if not admin.site.is_registered(user_model):
        return ""
    meta = user_model._meta
    return reverse(f"admin:{meta.app_label}_{meta.model_name}_changelist")


def _core_kpis() -> list[dict[str, Any]]:
    from django.contrib.auth import get_user_model

    user_model = get_user_model()
    return [
        {
            "title": "Total Audit Events",
            "value": f"{AdminAuditLog.objects.count():,}",
            "subtitle": "Immutable mutation logs",
            "badge": "CORE",
            "tone": "info",
            "icon": "history",
            "url": reverse("admin:core_adminauditlog_changelist"),
            "permission": "core.view_adminauditlog",
        },
        {
            "title": "Active Staff Users",
            "value": f"{user_model.objects.filter(is_staff=True, is_active=True).count():,}",
            "subtitle": "Authorized operators",
            "badge": "RBAC",
            "tone": "neutral",
            "icon": "person",
            "url": _user_changelist_url(user_model),
            "permission": f"{user_model._meta.app_label}.view_{user_model._meta.model_name}",
        },
        {
            "title": "System Settings",
            "value": f"{SystemSetting.objects.count():,}",
            "subtitle": "Dynamic runtime flags",
            "badge": "CONFIG",
            "tone": "neutral",
            "icon": "settings",
            "url": reverse("admin:core_systemsetting_changelist"),
            "permission": "core.view_systemsetting",
        },
    ]


dashboard_registry.register_kpi("core_metrics", _core_kpis)


def get_system_status() -> dict[str, Any]:
    """Return lightweight runtime diagnostics displayed on the admin dashboard."""
    default_engine = connections["default"].vendor
    legacy_connected = "legacy" in settings.DATABASES
    domain_apps = [str(apps.get_app_config(label).verbose_name) for label in get_domain_app_labels()]
    return {
        "default_db": default_engine.upper(),
        "legacy_db_enabled": legacy_connected,
        "legacy_db_apps": list(getattr(settings, "LEGACY_DB_APPS", [])),
        "legacy_allow_migrate": bool(getattr(settings, "LEGACY_DB_ALLOW_MIGRATE", False)),
        "domain_apps": domain_apps,
        "debug_mode": settings.DEBUG,
    }


def dashboard_callback(request, context: dict[str, Any]) -> dict[str, Any]:
    """Unfold dashboard callback injecting KPIs, charts, audit feed, and runtime status."""
    charts = dashboard_registry.collect_charts(request.user)
    can_view_audit = request.user.has_perm("core.view_adminauditlog")
    recent_logs = list(AdminAuditLog.objects.select_related("actor")[:10]) if can_view_audit else []

    context.update(
        {
            "dashboard_kpis": dashboard_registry.collect_kpis(request.user),
            "dashboard_charts": charts,
            "can_view_audit": can_view_audit,
            "recent_audit_logs": recent_logs,
            "system_status": get_system_status(),
            "site_header_display": getattr(settings, "UNFOLD", {}).get("SITE_HEADER", "Portable Django Admin"),
        }
    )
    return context
