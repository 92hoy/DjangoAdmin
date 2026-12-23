"""Core admin building blocks exported for domain apps."""

from core.admin.base import BasePortableAdmin
from core.admin.mixins import (
    AuditLoggingMixin,
    ExportMixin,
    LegacyTableSafeMixin,
    SoftDeleteAdminMixin,
    StatusBadgeMixin,
)
from core.admin.site import dashboard_callback, dashboard_registry

__all__ = [
    "AuditLoggingMixin",
    "BasePortableAdmin",
    "ExportMixin",
    "LegacyTableSafeMixin",
    "SoftDeleteAdminMixin",
    "StatusBadgeMixin",
    "dashboard_callback",
    "dashboard_registry",
]
