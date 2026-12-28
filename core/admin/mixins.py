"""Reusable Django Admin mixins engineered for portability and safety.

Each mixin has a single responsibility so domain apps can either inherit
`BasePortableAdmin` or compose only the mixins they need (e.g., `LegacyTableSafeMixin`
+ `ExportMixin` on a read-only external table).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.utils.html import format_html

from core.models import AdminAuditLog
from core.services.audit import (
    compute_model_diff,
    record_audit_log,
    snapshot_model_instance,
)
from core.services.export import export_queryset_to_csv, export_queryset_to_json
from core.services.tracking import tracking_values

BADGE_TONE_STYLES: dict[str, str] = {
    "success": "background:#dcfce7;color:#166534;border:1px solid #bbf7d0;",
    "warning": "background:#fef3c7;color:#92400e;border:1px solid #fde68a;",
    "danger": "background:#ffe4e6;color:#9f1239;border:1px solid #fecdd3;",
    "info": "background:#e0f2fe;color:#075985;border:1px solid #bae6fd;",
    "neutral": "background:#f1f5f9;color:#334155;border:1px solid #e2e8f0;",
}


def supports_soft_delete(model) -> bool:
    return hasattr(model, "is_deleted") and hasattr(model, "all_objects")


class SoftDeleteStatusFilter(admin.SimpleListFilter):
    """Filter soft-deletable models by Active, Deleted, or All records."""

    title = "Record Status"
    parameter_name = "soft_delete_status"

    def lookups(self, request, model_admin):
        return (
            ("active", "Active only"),
            ("deleted", "Deleted only"),
            ("all", "All records"),
        )

    def queryset(self, request, queryset):
        if request.method == "POST" and request.POST.get("action") == "restore_selected":
            return queryset
        value = self.value()
        if value == "deleted":
            return queryset.filter(is_deleted=True)
        if value == "all":
            return queryset
        if value == "active" or value is None:
            return queryset.filter(is_deleted=False)
        return queryset


class AuditLoggingMixin:
    """Automatically records CREATE, UPDATE (field diff), and DELETE audit logs."""

    def _audit_meta(self, obj) -> tuple[str, str, str, str]:
        return (
            obj._meta.app_label,
            obj._meta.model_name,
            str(obj.pk or ""),
            str(obj),
        )

    def _delete_audit_action(self) -> str:
        if supports_soft_delete(self.model):
            return AdminAuditLog.Action.SOFT_DELETE
        return AdminAuditLog.Action.DELETE

    def save_model(self, request, obj, form, change) -> None:
        before_snapshot: dict[str, Any] = {}
        if change and obj.pk:
            # Query unfiltered manager if present so soft-deleted edits are tracked
            manager = getattr(obj.__class__, "all_objects", obj.__class__.objects)
            existing = manager.filter(pk=obj.pk).first()
            if existing is not None:
                before_snapshot = snapshot_model_instance(existing)

        for name, value in tracking_values(type(obj), request.user, is_create=not change).items():
            # Keep an explicit creator/creation time if one was already set
            if name.startswith("created_") and getattr(obj, obj._meta.get_field(name).attname):
                continue
            setattr(obj, name, value)

        super().save_model(request, obj, form, change)

        after_snapshot = snapshot_model_instance(obj)
        diff = compute_model_diff(before_snapshot, after_snapshot) if change else after_snapshot
        action = AdminAuditLog.Action.UPDATE if change else AdminAuditLog.Action.CREATE
        app_label, model_name, object_id, object_repr = self._audit_meta(obj)

        record_audit_log(
            action=action,
            app_label=app_label,
            model_name=model_name,
            object_id=object_id,
            object_repr=object_repr,
            changes=diff,
            actor=request.user,
        )

    def delete_model(self, request, obj) -> None:
        snapshot = snapshot_model_instance(obj)
        app_label, model_name, object_id, object_repr = self._audit_meta(obj)
        super().delete_model(request, obj)
        record_audit_log(
            action=self._delete_audit_action(),
            app_label=app_label,
            model_name=model_name,
            object_id=object_id,
            object_repr=object_repr,
            changes={"deleted_snapshot": snapshot},
            actor=request.user,
        )

    def delete_queryset(self, request, queryset: QuerySet) -> None:
        count = queryset.count()
        model = queryset.model
        soft = supports_soft_delete(model)
        super().delete_queryset(request, queryset)
        record_audit_log(
            action=AdminAuditLog.Action.SOFT_DELETE if soft else AdminAuditLog.Action.BULK_ACTION,
            app_label=model._meta.app_label,
            model_name=model._meta.model_name,
            object_repr=f"{'Soft' if soft else 'Bulk'} deleted {count} record(s)",
            changes={"action": "delete_selected", "count": count},
            actor=request.user,
        )


class SoftDeleteAdminMixin:
    """Enables reversible soft-delete/restore actions for models with `is_deleted`."""

    def get_queryset(self, request):
        if supports_soft_delete(self.model):
            qs = self.model.all_objects.get_queryset()
            ordering = self.get_ordering(request)
            if ordering:
                qs = qs.order_by(*ordering)
            return qs
        return super().get_queryset(request)

    def get_list_filter(self, request):
        filters = list(super().get_list_filter(request))
        if supports_soft_delete(self.model) and SoftDeleteStatusFilter not in filters:
            filters.append(SoftDeleteStatusFilter)
        return filters

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not supports_soft_delete(self.model):
            actions.pop("soft_delete_selected", None)
            actions.pop("restore_selected", None)
        return actions

    def delete_model(self, request, obj) -> None:
        """The change-form Delete button moves the record to trash instead of erasing it."""
        if supports_soft_delete(self.model):
            obj.soft_delete()
        else:
            super().delete_model(request, obj)

    def get_deleted_objects(self, objs, request):
        # Nothing cascades on soft delete, so related/PROTECTed rows must not block it
        if not supports_soft_delete(self.model):
            return super().get_deleted_objects(objs, request)
        names = [str(obj) for obj in objs]
        meta = self.model._meta
        missing = set() if self.has_delete_permission(request) else {meta.verbose_name}
        return names, {meta.verbose_name_plural: len(names)}, missing, []

    @admin.action(permissions=["delete"], description="Soft delete selected records")
    def soft_delete_selected(self, request, queryset: QuerySet) -> None:
        active_qs = queryset.filter(is_deleted=False)
        count = active_qs.count()
        active_qs.delete()
        record_audit_log(
            action=AdminAuditLog.Action.SOFT_DELETE,
            app_label=self.model._meta.app_label,
            model_name=self.model._meta.model_name,
            object_repr=f"Soft deleted {count} record(s)",
            changes={"count": count},
            actor=request.user,
        )
        self.message_user(request, f"{count} record(s) moved to trash.", level=messages.SUCCESS)

    @admin.action(permissions=["change"], description="Restore selected records")
    def restore_selected(self, request, queryset: QuerySet) -> None:
        deleted_qs = queryset.filter(is_deleted=True)
        count = deleted_qs.count()
        deleted_qs.restore()
        record_audit_log(
            action=AdminAuditLog.Action.RESTORE,
            app_label=self.model._meta.app_label,
            model_name=self.model._meta.model_name,
            object_repr=f"Restored {count} record(s)",
            changes={"count": count},
            actor=request.user,
        )
        self.message_user(request, f"{count} record(s) restored.", level=messages.SUCCESS)


class ExportMixin:
    """Adds streaming CSV (UTF-8 BOM) and JSON export actions to any ModelAdmin."""

    export_fields: tuple[str, ...] | None = None
    export_max_rows: int = 50000

    def _get_export_fields(self) -> list[str]:
        if self.export_fields:
            return list(self.export_fields)
        return [field.name for field in self.model._meta.concrete_fields]

    def _build_export_filename(self, ext: str) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{self.model._meta.app_label}_{self.model._meta.model_name}_{timestamp}.{ext}"

    @admin.action(permissions=["view"], description="Export selected as CSV (Excel UTF-8)")
    def export_as_csv(self, request, queryset: QuerySet):
        fields = self._get_export_fields()
        filename = self._build_export_filename("csv")
        record_audit_log(
            action=AdminAuditLog.Action.EXPORT,
            app_label=self.model._meta.app_label,
            model_name=self.model._meta.model_name,
            object_repr=f"CSV export ({queryset.count()} rows)",
            changes={"format": "csv", "fields": fields, "filename": filename},
            actor=request.user,
        )
        return export_queryset_to_csv(queryset, fields, filename=filename, max_rows=self.export_max_rows)

    @admin.action(permissions=["view"], description="Export selected as JSON")
    def export_as_json(self, request, queryset: QuerySet):
        fields = self._get_export_fields()
        filename = self._build_export_filename("json")
        record_audit_log(
            action=AdminAuditLog.Action.EXPORT,
            app_label=self.model._meta.app_label,
            model_name=self.model._meta.model_name,
            object_repr=f"JSON export ({queryset.count()} rows)",
            changes={"format": "json", "fields": fields, "filename": filename},
            actor=request.user,
        )
        return export_queryset_to_json(queryset, fields, filename=filename, max_rows=self.export_max_rows)


class LegacyTableSafeMixin:
    """Safe pagination defaults preventing slow full-table COUNT(*) on large/legacy tables."""

    show_full_result_count = False
    list_per_page = 30
    list_max_show_all = 200
    preserve_filters = True


class StatusBadgeMixin:
    """Helper for rendering consistent pill badges across all domain admins."""

    def render_badge(self, label: str, tone: str = "neutral"):
        style = BADGE_TONE_STYLES.get(tone, BADGE_TONE_STYLES["neutral"])
        return format_html(
            '<span style="display:inline-flex;align-items:center;padding:2px 10px;'
            'border-radius:9999px;font-size:11px;font-weight:600;line-height:1.4;'
            'white-space:nowrap;{}">{}</span>',
            style,
            label,
        )
