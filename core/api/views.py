"""Core REST API views: Health Check, Audit Logs, System Settings, and Dashboard Summary."""

from __future__ import annotations

from django.db import connections
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.admin.site import dashboard_registry, get_system_status
from core.api.mixins import AuditedModelViewSetMixin
from core.api.serializers import AdminAuditLogSerializer, SystemSettingSerializer
from core.models import AdminAuditLog, SystemSetting


class HealthCheckView(APIView):
    """Public lightweight health probe checking database connectivity."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["System"], summary="Service & DB health check")
    def get(self, request):
        db_ok = True
        db_error = None
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception as exc:
            db_ok = False
            db_error = str(exc)

        payload = {
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "error",
        }
        if db_error:
            payload["error"] = db_error
        return Response(payload, status=200 if db_ok else 503)


@extend_schema(tags=["Core"])
class AdminAuditLogViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Read-only API endpoint for querying immutable admin audit logs."""

    queryset = AdminAuditLog.objects.select_related("actor").all()
    serializer_class = AdminAuditLogSerializer
    filterset_fields = ["action", "app_label", "model_name", "actor_username"]
    search_fields = ["actor_username", "object_repr", "object_id", "ip_address"]
    ordering_fields = ["created_at", "action"]


@extend_schema(tags=["Core"])
class SystemSettingViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """CRUD API for dynamic runtime settings with automatic audit logging."""

    queryset = SystemSetting.objects.select_related("updated_by").all()
    serializer_class = SystemSettingSerializer
    filterset_fields = ["value_type", "is_public"]
    search_fields = ["key", "description"]
    ordering_fields = ["key", "updated_at"]


class DashboardSummaryView(APIView):
    """JSON summary of all registered dashboard KPIs, charts, and runtime diagnostics."""

    @extend_schema(tags=["Core"], summary="Aggregated dashboard KPIs & charts")
    def get(self, request):
        return Response(
            {
                "kpis": dashboard_registry.collect_kpis(),
                "charts": dashboard_registry.collect_charts(),
                "system_status": get_system_status(),
            }
        )
