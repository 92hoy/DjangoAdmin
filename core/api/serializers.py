"""Serializers for Core operational APIs."""

from rest_framework import serializers

from core.models import AdminAuditLog, SystemSetting


class AdminAuditLogSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(read_only=True)

    class Meta:
        model = AdminAuditLog
        fields = [
            "id",
            "created_at",
            "action",
            "actor",
            "actor_username",
            "app_label",
            "model_name",
            "object_id",
            "object_repr",
            "changes",
            "ip_address",
        ]
        read_only_fields = fields


class SystemSettingSerializer(serializers.ModelSerializer):
    updated_by_username = serializers.CharField(source="updated_by.username", read_only=True, default=None)

    class Meta:
        model = SystemSetting
        fields = [
            "id",
            "key",
            "value",
            "value_type",
            "description",
            "is_public",
            "updated_at",
            "updated_by",
            "updated_by_username",
        ]
        read_only_fields = ["id", "updated_at", "updated_by", "updated_by_username"]
