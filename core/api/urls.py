"""URL routes for Core REST APIs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from core.api.views import (
    AdminAuditLogViewSet,
    DashboardSummaryView,
    SystemSettingViewSet,
)

router = DefaultRouter()
router.register("audit-logs", AdminAuditLogViewSet, basename="audit-log")
router.register("settings", SystemSettingViewSet, basename="system-setting")

urlpatterns = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("", include(router.urls)),
]
