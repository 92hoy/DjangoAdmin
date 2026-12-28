"""Declarative RBAC role presets for consistent multi-environment permissions.

Running `python manage.py sync_roles` idempotently reconciles Django `Group`
records and attaches matching permissions across all installed apps.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

# Expands to every installed domain app (see `core.domains`), so newly attached apps
# receive role permissions without editing this file.
DOMAIN = "@domain"


@dataclass(frozen=True)
class RolePreset:
    name: str
    description: str
    # List of (app_label, action_prefix) where action_prefix can be
    # "view", "add", "change", "delete", or "*" for all actions on that app.
    # app_label may be "*" (everything) or DOMAIN (all domain apps).
    rules: tuple[tuple[str, str], ...]


ROLE_PRESETS: tuple[RolePreset, ...] = (
    RolePreset(
        name="SuperAdmin",
        description="Full administrative access across core and all installed domains.",
        rules=(("*", "*"),),
    ),
    RolePreset(
        name="OperationsManager",
        description="Manage day-to-day domain operations and read audit logs/settings.",
        rules=(
            (DOMAIN, "*"),
            ("core", "view"),
        ),
    ),
    RolePreset(
        name="CatalogEditor",
        description="Read domain data; apps grant add/change via `register_role_rules`.",
        rules=((DOMAIN, "view"),),
    ),
    RolePreset(
        name="CSViewer",
        description="Read-only access for customer support inquiries.",
        rules=((DOMAIN, "view"),),
    ),
    RolePreset(
        name="Auditor",
        description="Read-only compliance access to audit logs, settings, and domain data.",
        rules=(
            ("core", "view"),
            ("auth", "view"),
            (DOMAIN, "view"),
        ),
    ),
)

_extra_rules: dict[str, dict[str, tuple[tuple[str, str], ...]]] = {}


def register_role_rules(key: str, role_name: str, rules: tuple[tuple[str, str], ...]) -> None:
    """Let a domain app widen an existing role from its own `AppConfig.ready()`."""
    if role_name not in {preset.name for preset in ROLE_PRESETS}:
        raise ValueError(f"Unknown role preset: {role_name}")
    _extra_rules.setdefault(role_name, {})[key] = rules


def get_role_presets() -> tuple[RolePreset, ...]:
    """Return presets merged with the rules registered by domain apps."""
    return tuple(
        replace(
            preset,
            rules=preset.rules
            + tuple(rule for rules in _extra_rules.get(preset.name, {}).values() for rule in rules),
        )
        for preset in ROLE_PRESETS
    )
