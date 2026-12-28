"""Actor and timestamp stamping that also works on tables Django does not own.

Legacy tables often have an `updated_by` integer pointing at *their* user table, or
a NOT NULL `created_at` without any default. Only columns that are safe to fill are
returned here; everything else stays an ordinary editable field.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.db import models, router
from django.utils import timezone

CREATED_AT_FIELDS = ("created_at",)
UPDATED_AT_FIELDS = ("updated_at",)
CREATED_BY_FIELDS = ("created_by",)
UPDATED_BY_FIELDS = ("updated_by",)


def _fields(model) -> dict[str, models.Field]:
    return {field.name: field for field in model._meta.concrete_fields}


def _is_actor_field(model, field: models.Field | None) -> bool:
    """True when the column is a FK to this project's user model in the same database."""
    user_model = get_user_model()
    return (
        isinstance(field, models.ForeignKey)
        and field.related_model is user_model
        and router.db_for_write(model) == router.db_for_write(user_model)
    )


def _needs_timestamp(field: models.Field | None) -> bool:
    """True for date columns without auto_now/auto_now_add/default of their own."""
    return (
        isinstance(field, models.DateField)
        and not getattr(field, "auto_now", False)
        and not getattr(field, "auto_now_add", False)
        and not field.has_default()
    )


def _now_for(field: models.Field) -> Any:
    if isinstance(field, models.DateTimeField):
        return timezone.now()
    return timezone.localdate()


def managed_field_names(model) -> set[str]:
    """Names of tracking fields filled automatically (rendered read-only in admin)."""
    fields = _fields(model)
    names = {
        name
        for name in (*CREATED_BY_FIELDS, *UPDATED_BY_FIELDS)
        if _is_actor_field(model, fields.get(name))
    }
    names |= {
        name
        for name in (*CREATED_AT_FIELDS, *UPDATED_AT_FIELDS)
        if isinstance(fields.get(name), models.DateField)
    }
    return names


def tracking_values(model, user, *, is_create: bool) -> dict[str, Any]:
    """Return the field values to stamp for a create or an update."""
    fields = _fields(model)
    values: dict[str, Any] = {}

    if getattr(user, "is_authenticated", False):
        actor_names = (*CREATED_BY_FIELDS, *UPDATED_BY_FIELDS) if is_create else UPDATED_BY_FIELDS
        for name in actor_names:
            if _is_actor_field(model, fields.get(name)):
                values[name] = user

    time_names = (*CREATED_AT_FIELDS, *UPDATED_AT_FIELDS) if is_create else UPDATED_AT_FIELDS
    for name in time_names:
        if _needs_timestamp(fields.get(name)):
            values[name] = _now_for(fields[name])
    return values
