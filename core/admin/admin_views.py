"""Admin registrations for Core models (`AdminAuditLog`, `SystemSetting`, `User`, `Group`)."""

from __future__ import annotations

import json

from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.utils.html import format_html
from unfold.admin import ModelAdmin as UnfoldModelAdmin
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from core.admin.base import BasePortableAdmin
from core.admin.mixins import ExportMixin, LegacyTableSafeMixin, StatusBadgeMixin
from core.models import AdminAuditLog, SystemSetting

ACTION_TONES: dict[str, str] = {
    AdminAuditLog.Action.CREATE: "success",
    AdminAuditLog.Action.UPDATE: "info",
    AdminAuditLog.Action.DELETE: "danger",
    AdminAuditLog.Action.SOFT_DELETE: "warning",
    AdminAuditLog.Action.RESTORE: "success",
    AdminAuditLog.Action.EXPORT: "neutral",
    AdminAuditLog.Action.BULK_ACTION: "warning",
    AdminAuditLog.Action.SECURITY_BLOCK: "danger",
    AdminAuditLog.Action.AUTH_TOKEN: "info",
}


@admin.register(AdminAuditLog)
class AdminAuditLogAdmin(ExportMixin, LegacyTableSafeMixin, StatusBadgeMixin, UnfoldModelAdmin):
    """Strictly read-only immutable audit trail viewer."""

    list_display = (
        "created_at",
        "action_badge",
        "actor_display",
        "target_display",
        "object_repr",
        "ip_address",
    )
    list_filter = ("action", "app_label", "model_name", "created_at")
    search_fields = ("actor_username", "app_label", "model_name", "object_id", "object_repr", "ip_address")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    actions = ("export_as_csv", "export_as_json")
    export_fields = (
        "id",
        "created_at",
        "action",
        "actor_username",
        "app_label",
        "model_name",
        "object_id",
        "object_repr",
        "ip_address",
        "changes",
    )
    readonly_fields = (
        "created_at",
        "action",
        "actor",
        "actor_username",
        "app_label",
        "model_name",
        "object_id",
        "object_repr",
        "ip_address",
        "user_agent",
        "formatted_changes",
    )
    exclude = ("changes",)

    @admin.display(description="Action", ordering="action")
    def action_badge(self, obj: AdminAuditLog):
        return self.render_badge(obj.get_action_display(), ACTION_TONES.get(obj.action, "neutral"))

    @admin.display(description="Actor", ordering="actor_username")
    def actor_display(self, obj: AdminAuditLog) -> str:
        return obj.actor_username or "system"

    @admin.display(description="Target", ordering="model_name")
    def target_display(self, obj: AdminAuditLog) -> str:
        suffix = f"#{obj.object_id}" if obj.object_id else ""
        return f"{obj.app_label}.{obj.model_name}{suffix}"

    @admin.display(description="Changes (JSON Diff)")
    def formatted_changes(self, obj: AdminAuditLog):
        pretty = json.dumps(obj.changes or {}, indent=2, ensure_ascii=False)
        return format_html(
            '<pre class="rounded-lg bg-slate-950 p-4 text-xs text-emerald-300 overflow-x-auto">{}</pre>',
            pretty,
        )

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(SystemSetting)
class SystemSettingAdmin(BasePortableAdmin):
    """Dynamic runtime configuration admin with audit logging and export."""

    list_display = ("key", "value_type_badge", "value_preview", "is_public_badge", "updated_by", "updated_at")
    list_filter = ("value_type", "is_public")
    search_fields = ("key", "description", "value")
    ordering = ("key",)
    readonly_fields = ("updated_at", "updated_by")

    @admin.display(description="Type", ordering="value_type")
    def value_type_badge(self, obj: SystemSetting):
        return self.render_badge(obj.value_type, "info")

    @admin.display(description="Value")
    def value_preview(self, obj: SystemSetting) -> str:
        if any(k in obj.key.lower() for k in ("secret", "token", "key", "password")):
            return "***MASKED***"
        text = obj.value or ""
        return text if len(text) <= 60 else f"{text[:57]}..."

    @admin.display(description="Visibility", ordering="is_public")
    def is_public_badge(self, obj: SystemSetting):
        if obj.is_public:
            return self.render_badge("Public", "success")
        return self.render_badge("Internal", "neutral")


# Re-register Django auth models with Unfold theme consistency
admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(BaseUserAdmin, UnfoldModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, UnfoldModelAdmin):
    pass
