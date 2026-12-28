"""Core REST API views: Health Check, Token Auth, Audit Logs, Settings, Dashboard Summary."""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.cache import cache
from django.db import connections
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from core.admin.site import dashboard_registry, get_system_status
from core.api.mixins import AuditedModelViewSetMixin
from core.api.permissions import IsAdminStaff, StaffModelPermissions
from core.api.serializers import (
    AdminAuditLogSerializer,
    DashboardSummarySerializer,
    HealthCheckSerializer,
    SystemSettingSerializer,
    TokenObtainRequestSerializer,
    TokenObtainResponseSerializer,
    TokenRevokeResponseSerializer,
)
from core.middleware import extract_client_ip
from core.models import AdminAuditLog, SystemSetting
from core.services.audit import record_audit_log


class StaffAPIMixin:
    """Explicit auth so Core APIs stay protected whatever the host's DRF defaults are."""

    authentication_classes = [SessionAuthentication, TokenAuthentication]
    permission_classes = [IsAdminStaff]


class StaffModelAPIMixin(StaffAPIMixin):
    permission_classes = [StaffModelPermissions]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]


class AuthTokenThrottle(SimpleRateThrottle):
    """Per-IP limit on token requests; falls back to 10/min without a configured rate."""

    scope = "auth_token"

    def get_rate(self) -> str:
        return self.THROTTLE_RATES.get(self.scope) or "10/min"

    def get_cache_key(self, request, view) -> str:
        ident = extract_client_ip(request) or "unknown"
        return self.cache_format % {"scope": self.scope, "ident": ident}


def _probe_db(alias: str) -> tuple[bool, str | None]:
    try:
        with connections[alias].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True, None
    except Exception as exc:
        return False, str(exc)


class HealthCheckView(APIView):
    """Public lightweight health probe checking default DB, optional legacy DB, and cache."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    @extend_schema(
        tags=["System"],
        summary="Service, DB & cache health check",
        responses={200: HealthCheckSerializer, 503: HealthCheckSerializer},
    )
    def get(self, request):
        db_ok, db_error = _probe_db("default")
        legacy_status = None
        if "legacy" in settings.DATABASES:
            legacy_ok, _ = _probe_db("legacy")
            legacy_status = "connected" if legacy_ok else "error"

        cache_ok = True
        try:
            probe_key = "core:health:probe"
            cache.set(probe_key, "1", timeout=5)
            cache_ok = cache.get(probe_key) == "1"
        except Exception:
            cache_ok = False

        overall_ok = db_ok and cache_ok and legacy_status != "error"
        payload: dict[str, str] = {
            "status": "ok" if overall_ok else "degraded",
            "database": "connected" if db_ok else "error",
            "cache": "ok" if cache_ok else "error",
        }
        if legacy_status is not None:
            payload["legacy_database"] = legacy_status
        if db_error:
            payload["error"] = db_error
        return Response(payload, status=status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE)


class TokenObtainView(APIView):
    """Issue a DRF API token for authenticated staff administrators (rate-limited)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthTokenThrottle]

    @extend_schema(
        tags=["Core"],
        summary="Obtain staff API token",
        request=TokenObtainRequestSerializer,
        responses={200: TokenObtainResponseSerializer},
    )
    def post(self, request):
        serializer = TokenObtainRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]
        user = authenticate(request=request, username=username, password=password)

        if user is None:
            record_audit_log(
                action=AdminAuditLog.Action.AUTH_TOKEN,
                app_label="core",
                model_name="authtoken",
                object_repr=f"Failed token issuance for '{username}'",
                changes={"event": "token_issue_failed", "username": username},
                actor=None,
            )
            return Response(
                {"detail": "Invalid credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active or not user.is_staff:
            return Response(
                {"detail": "Staff administrator privileges are required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        token, _ = Token.objects.get_or_create(user=user)
        record_audit_log(
            action=AdminAuditLog.Action.AUTH_TOKEN,
            app_label="core",
            model_name="authtoken",
            object_id=str(user.pk),
            object_repr=f"Issued API token for '{user.get_username()}'",
            # NEVER store the raw token value in audit logs
            changes={"event": "token_issued", "token": "***MASKED***"},
            actor=user,
        )
        return Response(
            {
                "token": token.key,
                "username": user.get_username(),
                "is_superuser": user.is_superuser,
            }
        )


class TokenRevokeView(StaffAPIMixin, APIView):
    """Revoke (delete) the caller's active DRF API token."""

    @extend_schema(
        tags=["Core"],
        summary="Revoke caller API token",
        request=None,
        responses={200: TokenRevokeResponseSerializer},
    )
    def post(self, request):
        deleted_count, _ = Token.objects.filter(user=request.user).delete()
        record_audit_log(
            action=AdminAuditLog.Action.AUTH_TOKEN,
            app_label="core",
            model_name="authtoken",
            object_id=str(request.user.pk),
            object_repr=f"Revoked API token for '{request.user.get_username()}'",
            changes={"event": "token_revoked", "deleted": bool(deleted_count)},
            actor=request.user,
        )
        return Response({"detail": "API token revoked." if deleted_count else "No active token found."})


@extend_schema(tags=["Core"])
class AdminAuditLogViewSet(
    StaffModelAPIMixin,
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
class SystemSettingViewSet(StaffModelAPIMixin, AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """CRUD API for dynamic runtime settings with automatic audit logging."""

    queryset = SystemSetting.objects.select_related("updated_by").all()
    serializer_class = SystemSettingSerializer
    filterset_fields = ["value_type", "is_public"]
    search_fields = ["key", "description"]
    ordering_fields = ["key", "updated_at"]


class DashboardSummaryView(StaffAPIMixin, APIView):
    """JSON summary of all registered dashboard KPIs, charts, and runtime diagnostics."""

    @extend_schema(
        tags=["Core"],
        summary="Aggregated dashboard KPIs & charts",
        responses={200: DashboardSummarySerializer},
    )
    def get(self, request):
        return Response(
            {
                "kpis": dashboard_registry.collect_kpis(request.user),
                "charts": dashboard_registry.collect_charts(request.user),
                "system_status": get_system_status(),
            }
        )
