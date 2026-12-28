"""Root URL configuration for Portable Django Admin.

Domain API routes follow `settings.DOMAIN_APPS`, so adding or removing a domain app
never requires editing this file.
"""

from importlib.util import find_spec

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

# Plug-and-play Domain APIs: any app in DOMAIN_APPS shipping `api/urls.py` is mounted
for app_config in apps.get_app_configs():
    if app_config.name in settings.DOMAIN_APPS or any(
        entry.startswith(f"{app_config.name}.") for entry in settings.DOMAIN_APPS
    ):
        api_urls = f"{app_config.name}.api.urls"
        if find_spec(f"{app_config.name}.api") and find_spec(api_urls):
            urlpatterns.append(path(f"api/v1/{app_config.label}/", include(api_urls)))
