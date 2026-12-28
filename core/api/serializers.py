"""Serializers for Core operational and authentication APIs."""

from rest_framework import serializers

from core.models import AdminAuditLog, SystemSetting
from core.services.audit import MASKED_VALUE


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
    updated_by_username = serializers.CharField(source="updated_by.get_username", read_only=True, default=None)

    class Meta:
        model = SystemSetting
        fields = [
            "id",
            "key",
            "value",
            "value_type",
            "description",
            "is_public",
            "is_secret",
            "updated_at",
            "updated_by",
            "updated_by_username",
        ]
        read_only_fields = ["id", "updated_at", "updated_by", "updated_by_username"]

    def validate(self, attrs):
        # A client echoing the mask back must not overwrite the stored secret with it
        stored = self.instance
        if stored is not None and stored.is_sensitive:
            if attrs.get("value") == MASKED_VALUE:
                attrs.pop("value")
            still_secret = SystemSetting.is_sensitive_key(
                attrs.get("key", stored.key), attrs.get("is_secret", stored.is_secret)
            )
            if "value" not in attrs and not still_secret:
                raise serializers.ValidationError(
                    {"value": "Enter a new value when turning a secret into a normal setting."}
                )
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.is_sensitive:
            data["value"] = MASKED_VALUE
        return data


class HealthCheckSerializer(serializers.Serializer):
    status = serializers.CharField()
    database = serializers.CharField()
    legacy_database = serializers.CharField(required=False)
    cache = serializers.CharField()
    error = serializers.CharField(required=False)


class DashboardSummarySerializer(serializers.Serializer):
    kpis = serializers.ListField(child=serializers.DictField())
    charts = serializers.ListField(child=serializers.DictField())
    system_status = serializers.DictField()


class TokenObtainRequestSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class TokenObtainResponseSerializer(serializers.Serializer):
    token = serializers.CharField()
    username = serializers.CharField()
    is_superuser = serializers.BooleanField()


class TokenRevokeResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
