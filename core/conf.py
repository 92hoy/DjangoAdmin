"""Settings helpers for mounting `core/` in any Django project.

This module is imported from settings files, so it must never import models.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Add to TEMPLATES[0]["DIRS"] so the dashboard wins over Unfold's own admin/index.html
TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

# Must be listed BEFORE `django.contrib.admin`
UNFOLD_APPS = ["unfold", "unfold.contrib.filters", "unfold.contrib.forms"]

# Must be listed AFTER `django.contrib.admin`
CORE_APPS = [
    "rest_framework",
    "rest_framework.authtoken",
    "django_filters",
    "core.apps.CoreConfig",
]

# Must be listed AFTER `AuthenticationMiddleware`
CORE_MIDDLEWARE = [
    "core.middleware.RequestContextMiddleware",
    "core.middleware.AdminIPAllowlistMiddleware",
]


def build_unfold_settings(
    title: str = "Portable Django Admin",
    header: str = "Portable Admin Console",
    subheader: str = "Core & Multi-Domain Operations",
) -> dict[str, Any]:
    """Return the `UNFOLD` setting wiring up the dashboard and automatic sidebar."""
    return {
        "SITE_TITLE": title,
        "SITE_HEADER": header,
        "SITE_SUBHEADER": subheader,
        "SITE_SYMBOL": "dashboard",
        "SHOW_HISTORY": True,
        "SHOW_VIEW_ON_SITE": False,
        "DASHBOARD_CALLBACK": "core.admin.site.dashboard_callback",
        "SIDEBAR": {
            "show_search": True,
            "show_all_applications": True,
            "navigation": "core.admin.navigation.build_sidebar",
        },
    }
