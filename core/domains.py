"""Discovery of domain apps, so nothing has to be listed by hand in `core/`."""

from __future__ import annotations

from django.contrib import admin


def get_domain_models() -> dict[str, list[type]]:
    """Map app label -> models registered with a `BasePortableAdmin` subclass (except core)."""
    from core.admin.base import BasePortableAdmin

    grouped: dict[str, list[type]] = {}
    for model, model_admin in admin.site._registry.items():
        label = model._meta.app_label
        if label != "core" and isinstance(model_admin, BasePortableAdmin):
            grouped.setdefault(label, []).append(model)
    return grouped


def get_domain_app_labels() -> list[str]:
    return list(get_domain_models())
