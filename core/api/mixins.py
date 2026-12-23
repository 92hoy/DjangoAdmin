"""Reusable DRF ViewSet mixin adding automatic audit logging and actor tracking."""

from __future__ import annotations

from core.models import AdminAuditLog
from core.services.audit import (
    compute_model_diff,
    record_audit_log,
    snapshot_model_instance,
)


class AuditedModelViewSetMixin:
    """Attach immutable audit logging to any DRF ModelViewSet."""

    def _audit_actor_kwargs(self, model_cls, is_create: bool) -> dict:
        field_names = {f.name for f in model_cls._meta.fields}
        kwargs: dict = {}
        if is_create and "created_by" in field_names:
            kwargs["created_by"] = self.request.user
        if "updated_by" in field_names:
            kwargs["updated_by"] = self.request.user
        return kwargs

    def perform_create(self, serializer):
        kwargs = self._audit_actor_kwargs(serializer.Meta.model, is_create=True)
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
        kwargs = self._audit_actor_kwargs(serializer.Meta.model, is_create=False)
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
