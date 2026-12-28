"""BasePortableAdmin combining all Core admin capabilities with Unfold UI."""

from unfold.admin import ModelAdmin as UnfoldModelAdmin

from core.admin.mixins import (
    AuditLoggingMixin,
    ExportMixin,
    LegacyTableSafeMixin,
    SoftDeleteAdminMixin,
    StatusBadgeMixin,
    supports_soft_delete,
)
from core.services.tracking import managed_field_names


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
    # Material icon shown next to the model in the sidebar
    sidebar_icon: str = "table_rows"

    def get_readonly_fields(self, request, obj=None):
        existing = list(super().get_readonly_fields(request, obj))
        # Tracking columns we cannot fill (e.g. a legacy integer `updated_by`) stay editable
        managed = managed_field_names(self.model)
        if supports_soft_delete(self.model):
            managed.add("deleted_at")
        existing.extend(f.name for f in self.model._meta.fields if f.name in managed and f.name not in existing)
        return tuple(existing)
