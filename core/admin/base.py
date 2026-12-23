"""BasePortableAdmin combining all Core admin capabilities with Unfold UI."""

from unfold.admin import ModelAdmin as UnfoldModelAdmin

from core.admin.mixins import (
    AuditLoggingMixin,
    ExportMixin,
    LegacyTableSafeMixin,
    SoftDeleteAdminMixin,
    StatusBadgeMixin,
)


class BasePortableAdmin(
    AuditLoggingMixin,
    SoftDeleteAdminMixin,
    ExportMixin,
    LegacyTableSafeMixin,
    StatusBadgeMixin,
    UnfoldModelAdmin,
):
    """Drop-in base class for any domain ModelAdmin.

    Automatically provides:
    - Immutable audit logging with field-level diff & secret masking
    - Soft-delete & restore workflow when model inherits `SoftDeleteMixin`
    - Streaming CSV (UTF-8 BOM) & JSON export actions
    - Safe pagination for large/legacy database tables
    - Consistent badge rendering helper (`self.render_badge`)
    - Modern Django Unfold styling
    """

    actions = (
        "soft_delete_selected",
        "restore_selected",
        "export_as_csv",
        "export_as_json",
    )
    readonly_fields_base: tuple[str, ...] = ("created_at", "updated_at", "created_by", "updated_by", "deleted_at")

    def get_readonly_fields(self, request, obj=None):
        existing = list(super().get_readonly_fields(request, obj))
        model_field_names = {f.name for f in self.model._meta.fields}
        for name in self.readonly_fields_base:
            if name in model_field_names and name not in existing:
                existing.append(name)
        return tuple(existing)
