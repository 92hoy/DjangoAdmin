"""Core abstract model mixins and operational infrastructure models.

Any new domain app can inherit from `BaseDomainModel` (or compose individual
mixins like `TimeStampedMixin`, `SoftDeleteMixin`, and `AuditUserMixin`).
"""

from __future__ import annotations

import json
import re
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import models
from django.utils import timezone

SENSITIVE_FIELD_KEYWORDS = {
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "access_key",
    "private_key",
    "credential",
}


def is_sensitive_field(field_name: str) -> bool:
    """Return True if a field name may hold secrets or credentials."""
    lowered = field_name.lower()
    return any(keyword in lowered for keyword in SENSITIVE_FIELD_KEYWORDS)


class SoftDeleteQuerySet(models.QuerySet):
    """QuerySet providing bulk soft-delete and restore helpers."""

    def delete(self) -> tuple[int, dict[str, int]]:
        count = self.update(is_deleted=True, deleted_at=timezone.now())
        return count, {self.model._meta.label: count}

    def hard_delete(self) -> tuple[int, dict[str, int]]:
        return super().delete()

    def restore(self) -> int:
        return self.update(is_deleted=False, deleted_at=None)

    def alive(self) -> SoftDeleteQuerySet:
        return self.filter(is_deleted=False)

    def deleted(self) -> SoftDeleteQuerySet:
        return self.filter(is_deleted=True)


class SoftDeleteManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Default manager returning only non-deleted rows."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        return SoftDeleteQuerySet(self.model, using=self._db).filter(is_deleted=False)


class AllObjectsManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Unfiltered manager returning both active and soft-deleted rows."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        return SoftDeleteQuerySet(self.model, using=self._db)


class TimeStampedMixin(models.Model):
    """Automatically tracks creation and modification timestamps."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="Created At")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Updated At")

    class Meta:
        abstract = True


class SoftDeleteMixin(models.Model):
    """Adds reversible logical deletion (`is_deleted`, `deleted_at`)."""

    is_deleted = models.BooleanField(default=False, db_index=True, verbose_name="Deleted")
    deleted_at = models.DateTimeField(null=True, blank=True, verbose_name="Deleted At")

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True

    def soft_delete(self, using: str | None = None) -> None:
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"], using=using)

    def delete(self, using=None, keep_parents=False) -> tuple[int, dict[str, int]]:
        """Match `QuerySet.delete()`: deleting an instance only moves it to trash."""
        self.soft_delete(using=using)
        return 1, {self._meta.label: 1}

    def hard_delete(self, using=None, keep_parents=False) -> tuple[int, dict[str, int]]:
        return super().delete(using=using, keep_parents=keep_parents)

    def restore(self, using: str | None = None) -> None:
        self.is_deleted = False
        self.deleted_at = None
        self.save(update_fields=["is_deleted", "deleted_at"], using=using)


class AuditUserMixin(models.Model):
    """Tracks which admin user created or last updated a record."""

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_created",
        verbose_name="Created By",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_updated",
        verbose_name="Updated By",
    )

    class Meta:
        abstract = True


class BaseDomainModel(TimeStampedMixin, SoftDeleteMixin, AuditUserMixin):
    """Convenience base model combining timestamps, soft delete, and actor fields."""

    class Meta:
        abstract = True


class AdminAuditLog(models.Model):
    """Immutable audit trail recording administrative mutations and exports."""

    class Action(models.TextChoices):
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"
        SOFT_DELETE = "SOFT_DELETE", "Soft Delete"
        RESTORE = "RESTORE", "Restore"
        EXPORT = "EXPORT", "Export"
        BULK_ACTION = "BULK_ACTION", "Bulk Action"
        SECURITY_BLOCK = "SECURITY_BLOCK", "Security Block"
        AUTH_TOKEN = "AUTH_TOKEN", "API Token"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admin_audit_logs",
        verbose_name="Actor",
    )
    actor_username = models.CharField(
        max_length=150,
        blank=True,
        db_index=True,
        verbose_name="Actor Username",
    )
    action = models.CharField(
        max_length=20,
        choices=Action.choices,
        db_index=True,
        verbose_name="Action",
    )
    app_label = models.CharField(max_length=100, db_index=True, verbose_name="App")
    model_name = models.CharField(max_length=100, db_index=True, verbose_name="Model")
    object_id = models.CharField(max_length=128, blank=True, db_index=True, verbose_name="Object ID")
    object_repr = models.CharField(max_length=255, blank=True, verbose_name="Object")
    changes = models.JSONField(default=dict, blank=True, verbose_name="Changes (Diff)")
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name="IP Address")
    user_agent = models.TextField(blank=True, verbose_name="User Agent")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="Timestamp")

    class Meta:
        verbose_name = "Audit Log"
        verbose_name_plural = "Audit Logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["app_label", "model_name", "object_id"]),
            models.Index(fields=["action", "created_at"]),
        ]

    def __str__(self) -> str:
        actor_label = self.actor_username or "system"
        return f"[{self.action}] {self.app_label}.{self.model_name}:{self.object_id} by {actor_label}"


class SystemSetting(models.Model):
    """Runtime key-value configuration manageable from Admin without redeploying."""

    CACHE_TTL_SECONDS = 300
    _CACHE_PREFIX = "core:setting:"
    _CACHE_MISS = object()

    class ValueType(models.TextChoices):
        STRING = "STRING", "String"
        INTEGER = "INTEGER", "Integer"
        BOOLEAN = "BOOLEAN", "Boolean"
        JSON = "JSON", "JSON"

    key = models.CharField(max_length=120, unique=True, db_index=True, verbose_name="Key")
    value = models.TextField(blank=True, verbose_name="Value")
    value_type = models.CharField(
        max_length=16,
        choices=ValueType.choices,
        default=ValueType.STRING,
        verbose_name="Type",
    )
    description = models.CharField(max_length=255, blank=True, verbose_name="Description")
    is_public = models.BooleanField(
        default=False,
        help_text="Indicates whether this setting may be safely exposed to client apps.",
        verbose_name="Public",
    )
    is_secret = models.BooleanField(
        default=False,
        help_text="Hide the value in admin, API, exports, and audit logs. "
        "Keys that look like credentials are always hidden.",
        verbose_name="Secret",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Updated At")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_system_settings",
        verbose_name="Updated By",
    )

    class Meta:
        verbose_name = "System Setting"
        verbose_name_plural = "System Settings"
        ordering = ["key"]

    def __str__(self) -> str:
        return f"{self.key} ({self.value_type})"

    @staticmethod
    def is_sensitive_key(key: str, is_secret: bool | None = False) -> bool:
        """True when flagged secret, or when the key name looks like a credential."""
        words = set(re.split(r"[^a-z0-9]+", key.lower()))
        return bool(is_secret) or is_sensitive_field(key) or bool(words & {"key", "pwd", "passwd", "dsn"})

    @property
    def is_sensitive(self) -> bool:
        return self.is_sensitive_key(self.key, self.is_secret)

    def get_masked_fields(self) -> set[str]:
        """Hook read by audit snapshots and exports (any model may define it)."""
        return {"value"} if self.is_sensitive else set()

    @classmethod
    def _cache_key(cls, key: str) -> str:
        return f"{cls._CACHE_PREFIX}{key}"

    def save(self, *args, **kwargs):
        # Invalidate cache for both previous key (on rename) and current key
        if self.pk:
            old_key = type(self).objects.filter(pk=self.pk).values_list("key", flat=True).first()
            if old_key and old_key != self.key:
                cache.delete(self._cache_key(old_key))
        super().save(*args, **kwargs)
        cache.delete(self._cache_key(self.key))

    def delete(self, *args, **kwargs):
        key = self.key
        result = super().delete(*args, **kwargs)
        cache.delete(self._cache_key(key))
        return result

    def get_typed_value(self) -> Any:
        """Convert the raw text value into its declared Python type."""
        raw = self.value
        if self.value_type == self.ValueType.INTEGER:
            return int(raw)
        if self.value_type == self.ValueType.BOOLEAN:
            return raw.strip().lower() in {"1", "true", "yes", "on"}
        if self.value_type == self.ValueType.JSON:
            return json.loads(raw) if raw.strip() else {}
        return raw

    @classmethod
    def get_value(cls, key: str, default: Any = None) -> Any:
        """Fetch a setting value by key with caching, safe fallback, and type coercion."""
        cache_key = cls._cache_key(key)
        cached = cache.get(cache_key, cls._CACHE_MISS)
        if cached is not cls._CACHE_MISS:
            return cached
        try:
            setting = cls.objects.get(key=key)
            value = setting.get_typed_value()
            cache.set(cache_key, value, cls.CACHE_TTL_SECONDS)
            return value
        except (cls.DoesNotExist, ValueError, json.JSONDecodeError):
            return default
