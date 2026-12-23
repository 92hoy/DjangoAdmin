"""Audit logging service with automatic diff calculation and secret masking."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import models

from core.middleware import get_current_context
from core.models import AdminAuditLog

SENSITIVE_FIELD_KEYWORDS = {
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "access_key",
    "private_key",
    "credential",
}

MASKED_VALUE = "***MASKED***"


def is_sensitive_field(field_name: str) -> bool:
    """Return True if a field name may hold secrets or credentials."""
    lowered = field_name.lower()
    return any(keyword in lowered for keyword in SENSITIVE_FIELD_KEYWORDS)


def serialize_value(value: Any) -> Any:
    """Convert Django field values into JSON-serializable primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, models.Model):
        return str(value)
    if isinstance(value, dict):
        return {str(k): serialize_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [serialize_value(v) for v in value]
    return str(value)


def snapshot_model_instance(instance: models.Model) -> dict[str, Any]:
    """Capture a flat dictionary snapshot of concrete fields on a model instance."""
    data: dict[str, Any] = {}
    for field in instance._meta.concrete_fields:
        name = field.name
        value = getattr(instance, field.attname, None)
        data[name] = MASKED_VALUE if is_sensitive_field(name) else serialize_value(value)
    return data


def compute_model_diff(
    old_data: dict[str, Any] | None,
    new_data: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Compute a field-level diff dictionary, masking sensitive fields."""
    old_data = old_data or {}
    new_data = new_data or {}
    diff: dict[str, dict[str, Any]] = {}

    for key in sorted(set(old_data.keys()) | set(new_data.keys())):
        if is_sensitive_field(key):
            before = MASKED_VALUE if key in old_data else None
            after = MASKED_VALUE if key in new_data else None
            if old_data.get(key) != new_data.get(key):
                diff[key] = {"before": before, "after": after}
            continue

        before = serialize_value(old_data.get(key))
        after = serialize_value(new_data.get(key))
        if before != after:
            diff[key] = {"before": before, "after": after}

    return diff


def record_audit_log(
    *,
    action: str,
    app_label: str,
    model_name: str,
    object_id: str = "",
    object_repr: str = "",
    changes: dict[str, Any] | None = None,
    actor: Any = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AdminAuditLog:
    """Persist an immutable `AdminAuditLog` entry using request context fallbacks."""
    ctx = get_current_context()
    resolved_actor = actor if actor is not None else ctx.user
    if resolved_actor is not None and not getattr(resolved_actor, "is_authenticated", False):
        resolved_actor = None

    resolved_ip = ip_address if ip_address is not None else ctx.ip_address
    resolved_ua = user_agent if user_agent is not None else ctx.user_agent

    actor_username = getattr(resolved_actor, "username", "") if resolved_actor else ""

    return AdminAuditLog.objects.create(
        actor=resolved_actor,
        actor_username=actor_username,
        action=action,
        app_label=app_label,
        model_name=model_name,
        object_id=str(object_id)[:128],
        object_repr=str(object_repr)[:255],
        changes=changes or {},
        ip_address=resolved_ip,
        user_agent=(resolved_ua or "")[:1000],
    )
