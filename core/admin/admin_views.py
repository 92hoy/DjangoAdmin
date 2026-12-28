"""Admin registrations for Core models (`AdminAuditLog`, `SystemSetting`, `User`, `Group`)."""

from __future__ import annotations

import json

from django import forms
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
from core.services.audit import MASKED_VALUE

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


class SystemSettingForm(forms.ModelForm):
    """Never sends a stored secret to the browser; an untouched mask keeps the old value."""

    class Meta:
        model = SystemSetting
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._stored_value = self.instance.value
        self._stored_secret = bool(self.instance.pk and self.instance.is_sensitive)
        if self._stored_secret and "value" in self.fields:
            self.initial["value"] = MASKED_VALUE
            self.fields["value"].help_text = "Hidden. Leave the mask as is to keep the current value."

    def clean(self):
        cleaned = super().clean()
        if self._stored_secret and cleaned.get("value") == MASKED_VALUE:
            if not SystemSetting.is_sensitive_key(cleaned.get("key") or "", cleaned.get("is_secret")):
                self.add_error("value", "Enter a new value when turning a secret into a normal setting.")
            cleaned["value"] = self._stored_value
        return cleaned


@admin.register(SystemSetting)
class SystemSettingAdmin(BasePortableAdmin):
    """Dynamic runtime configuration admin with audit logging and export."""

    list_display = ("key", "value_type_badge", "value_preview", "is_public_badge", "updated_by", "updated_at")
    form = SystemSettingForm
    list_filter = ("value_type", "is_public", "is_secret")
    # `value` is left out: searching it would let viewers guess masked secrets
    search_fields = ("key", "description")
    ordering = ("key",)
    readonly_fields = ("updated_at", "updated_by")

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        if obj is not None and not self.has_change_permission(request, obj):
            # Read-only pages print raw field values, so show the masked preview instead
            fields = ["value_preview" if name == "value" else name for name in fields]
        return fields

    def get_readonly_fields(self, request, obj=None):
        return (*super().get_readonly_fields(request, obj), "value_preview")

    @admin.display(description="Type", ordering="value_type")
    def value_type_badge(self, obj: SystemSetting):
        return self.render_badge(obj.value_type, "info")

    @admin.display(description="Value")
    def value_preview(self, obj: SystemSetting) -> str:
        if obj.is_sensitive:
            return MASKED_VALUE
        text = obj.value or ""
        return text if len(text) <= 60 else f"{text[:57]}..."

    @admin.display(description="Visibility", ordering="is_public")
    def is_public_badge(self, obj: SystemSetting):
        if obj.is_public:
            return self.render_badge("Public", "success")
        return self.render_badge("Internal", "neutral")


class UserAdmin(BaseUserAdmin, UnfoldModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm


class GroupAdmin(BaseGroupAdmin, UnfoldModelAdmin):
    pass


def _restyle(model, stock_admin: type, unfold_admin: type) -> None:
    """Swap Django's stock admin for the Unfold version, leaving host customizations alone.

    With a custom `AUTH_USER_MODEL`, Django never registers `User`; the host project
    registers its own user admin, which must not be replaced or duplicated.
    """
    if type(admin.site._registry.get(model)) is stock_admin:
        admin.site.unregister(model)
        admin.site.register(model, unfold_admin)


_restyle(User, BaseUserAdmin, UserAdmin)
_restyle(Group, BaseGroupAdmin, GroupAdmin)
