"""Root URL configuration for Portable Django Admin.

All domain API routes are mounted conditionally based on `apps.is_installed(...)`
so removing a domain app from `INSTALLED_APPS` never breaks URL resolution.
"""

from django.apps import apps
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from core.api.views import HealthCheckView

admin_prefix = settings.ADMIN_URL_PREFIX

urlpatterns = [
    path("", RedirectView.as_view(url=f"/{admin_prefix}", permanent=False), name="root-redirect"),
    path(admin_prefix, admin.site.urls),
    # Health check (public, lightweight DB probe)
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),
    # Core API
    path("api/v1/core/", include("core.api.urls")),
    # OpenAPI Schema & Interactive Docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

# Plug-and-play Domain APIs
if apps.is_installed("apps.commerce"):
    urlpatterns.append(path("api/v1/commerce/", include("apps.commerce.api.urls")))

if apps.is_installed("apps.erp"):
    urlpatterns.append(path("api/v1/erp/", include("apps.erp.api.urls")))
