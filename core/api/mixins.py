"""Reusable DRF ViewSet mixin adding automatic audit logging and actor tracking."""

from __future__ import annotations

from core.api.permissions import StaffModelPermissions
from core.models import AdminAuditLog
from core.services.audit import (
    compute_model_diff,
    record_audit_log,
    snapshot_model_instance,
)
from core.services.tracking import tracking_values


class AuditedModelViewSetMixin:
    """Attach model permissions and immutable audit logging to any DRF ModelViewSet."""

    permission_classes = [StaffModelPermissions]

    def _tracking_kwargs(self, serializer, is_create: bool) -> dict:
        values = tracking_values(serializer.Meta.model, self.request.user, is_create=is_create)
        return {k: v for k, v in values.items() if k not in serializer.validated_data}

    def perform_create(self, serializer):
        kwargs = self._tracking_kwargs(serializer, is_create=True)
        instance = serializer.save(**kwargs)
        record_audit_log(
            action=AdminAuditLog.Action.CREATE,
            app_label=instance._meta.app_label,
            model_name=instance._meta.model_name,
            object_id=str(instance.pk),
            object_repr=str(instance),
            changes=snapshot_model_instance(instance),
            actor=self.request.user,
        )

    def perform_update(self, serializer):
        before = snapshot_model_instance(serializer.instance)
        kwargs = self._tracking_kwargs(serializer, is_create=False)
        instance = serializer.save(**kwargs)
        after = snapshot_model_instance(instance)
        record_audit_log(
            action=AdminAuditLog.Action.UPDATE,
            app_label=instance._meta.app_label,
            model_name=instance._meta.model_name,
            object_id=str(instance.pk),
            object_repr=str(instance),
            changes=compute_model_diff(before, after),
            actor=self.request.user,
        )

    def perform_destroy(self, instance):
        snapshot = snapshot_model_instance(instance)
        app_label = instance._meta.app_label
        model_name = instance._meta.model_name
        obj_id = str(instance.pk)
        obj_repr = str(instance)
        if hasattr(instance, "soft_delete"):
            instance.soft_delete()
            action = AdminAuditLog.Action.SOFT_DELETE
        else:
            super().perform_destroy(instance)
            action = AdminAuditLog.Action.DELETE
        record_audit_log(
            action=action,
            app_label=app_label,
            model_name=model_name,
            object_id=obj_id,
            object_repr=obj_repr,
            changes={"deleted_snapshot": snapshot},
            actor=self.request.user,
        )
