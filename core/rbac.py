"""Declarative RBAC role presets for consistent multi-environment permissions.

Running `python manage.py sync_roles` idempotently reconciles Django `Group`
records and attaches matching permissions across all installed apps.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RolePreset:
    name: str
    description: str
    # List of (app_label, action_prefix) where action_prefix can be
    # "view", "add", "change", "delete", or "*" for all actions on that app.
    rules: tuple[tuple[str, str], ...]


ROLE_PRESETS: tuple[RolePreset, ...] = (
    RolePreset(
        name="SuperAdmin",
        description="Full administrative access across core and all installed domains.",
        rules=(("*", "*"),),
    ),
    RolePreset(
        name="OperationsManager",
        description="Manage day-to-day commerce/ERP operations and read audit logs/settings.",
        rules=(
            ("commerce", "*"),
            ("erp", "*"),
            ("core", "view"),
        ),
    ),
    RolePreset(
        name="CatalogEditor",
        description="Create and update catalog products/categories without deleting orders.",
        rules=(
            ("commerce", "view"),
            ("commerce", "add"),
            ("commerce", "change"),
            ("erp", "view"),
        ),
    ),
    RolePreset(
        name="CSViewer",
        description="Read-only access for customer support inquiries.",
        rules=(
            ("commerce", "view"),
            ("erp", "view"),
        ),
    ),
    RolePreset(
        name="Auditor",
        description="Read-only compliance access to audit logs, settings, and domain data.",
        rules=(
            ("core", "view"),
            ("auth", "view"),
            ("commerce", "view"),
            ("erp", "view"),
        ),
    ),
)
