"""Sidebar built from the admin registry: a registered model appears without extra config."""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import NoReverseMatch, reverse

from core.domains import get_domain_models
from core.models import AdminAuditLog, SystemSetting

DEFAULT_ICON = "table_rows"


def _model_item(request, model, icon: str | None = None, title: str | None = None) -> dict | None:
    model_admin = admin.site._registry.get(model)
    if model_admin is None or not model_admin.has_view_or_change_permission(request):
        return None
    meta = model._meta
    return {
        "title": title or str(meta.verbose_name_plural),
        "icon": icon or getattr(model_admin, "sidebar_icon", DEFAULT_ICON),
        "link": reverse(f"admin:{meta.app_label}_{meta.model_name}_changelist"),
    }


def _url_item(url_name: str, title: str, icon: str) -> dict | None:
    try:
        return {"title": title, "icon": icon, "link": reverse(url_name)}
    except NoReverseMatch:
        # Host projects may choose not to mount this route
        return None


def _group(title: str, items: list[dict | None], collapsible: bool = True) -> list[dict[str, Any]]:
    visible = [item for item in items if item]
    if not visible:
        return []
    return [{"title": title, "separator": True, "collapsible": collapsible, "items": visible}]


def build_sidebar(request) -> list[dict[str, Any]]:
    """Unfold `SIDEBAR.navigation` callback, limited to what the user may view."""
    navigation = _group(
        "Overview", [_url_item("admin:index", "Dashboard", "dashboard")], collapsible=False
    )
    navigation += _group(
        "Core Administration",
        [
            _model_item(request, AdminAuditLog, "history"),
            _model_item(request, SystemSetting, "settings"),
            _model_item(request, get_user_model(), "person"),
            _model_item(request, Group, "admin_panel_settings", "Roles & Groups"),
        ],
    )
    for app_label, models in get_domain_models().items():
        navigation += _group(
            str(apps.get_app_config(app_label).verbose_name),
            [_model_item(request, model) for model in models],
        )
    navigation += _group(
        "Developer & API",
        [
            _url_item("swagger-ui", "Swagger UI", "api"),
            _url_item("redoc", "ReDoc", "menu_book"),
            _url_item("health-check", "Health Check", "monitor_heart"),
        ],
    )
    return navigation
