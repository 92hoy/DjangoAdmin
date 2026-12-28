"""Base Django settings for Portable Django Admin.

All environment-specific settings inherit from this module and load configuration
from environment variables (or a local `.env` file).
"""

from __future__ import annotations

from pathlib import Path

import environ

from core.conf import TEMPLATE_DIR as CORE_TEMPLATE_DIR
from core.conf import UNFOLD_APPS, build_unfold_settings

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    ADMIN_URL_PREFIX=(str, "admin/"),
    ADMIN_SITE_TITLE=(str, "Portable Django Admin"),
    ADMIN_SITE_HEADER=(str, "Portable Admin Console"),
    ADMIN_SITE_SUBHEADER=(str, "Core & Multi-Domain Operations"),
    ADMIN_ALLOWED_IPS=(list, []),
    TRUSTED_PROXY_COUNT=(int, 0),
    DOMAIN_APPS=(list, ["apps.commerce", "apps.erp"]),
    API_THROTTLE_ANON=(str, "30/min"),
    API_THROTTLE_USER=(str, "120/min"),
    API_THROTTLE_AUTH=(str, "10/min"),
    SESSION_COOKIE_NAME=(str, "portable_admin_sessionid"),
    CSRF_COOKIE_NAME=(str, "portable_admin_csrftoken"),
    LEGACY_DB_APPS=(list, []),
    LEGACY_DB_ALLOW_MIGRATE=(bool, False),
    LANGUAGE_CODE=(str, "ko-kr"),
    TIME_ZONE=(str, "Asia/Seoul"),
    CSRF_TRUSTED_ORIGINS=(list, ["http://localhost:8000", "http://127.0.0.1:8000"]),
    SECURE_SSL_REDIRECT=(bool, False),
)

env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(env_file)

# Security
SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-only-insecure-secret-key-change-me")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

# Portable Admin URL, IP Allowlist & Cookie Isolation
ADMIN_URL_PREFIX = env("ADMIN_URL_PREFIX").lstrip("/")
if ADMIN_URL_PREFIX and not ADMIN_URL_PREFIX.endswith("/"):
    ADMIN_URL_PREFIX += "/"

ADMIN_ALLOWED_IPS = [ip.strip() for ip in env("ADMIN_ALLOWED_IPS") if ip.strip()]
# Everything under the REST API is covered too, including domain app endpoints
ADMIN_IP_PROTECTED_PREFIXES = ["/api/v1/"]
# Number of reverse proxies in front of Django that append to X-Forwarded-For (0 = ignore it)
TRUSTED_PROXY_COUNT = env("TRUSTED_PROXY_COUNT")
SESSION_COOKIE_NAME = env("SESSION_COOKIE_NAME")
CSRF_COOKIE_NAME = env("CSRF_COOKIE_NAME")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

# Application definition
# Keep `UNFOLD_APPS` strictly BEFORE `django.contrib.admin`.
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework.authtoken",
    "django_filters",
    "drf_spectacular",
]

# Service-agnostic Admin Core (MUST NEVER import from DOMAIN_APPS)
CORE_APPS = [
    "core.apps.CoreConfig",
]

# Plug-and-play Domain Apps (safe to add, replace, or remove independently)
# Set the DOMAIN_APPS env var to swap the samples for your own apps without editing this file.
DOMAIN_APPS = [app.strip() for app in env("DOMAIN_APPS") if app.strip()]

INSTALLED_APPS = UNFOLD_APPS + DJANGO_APPS + THIRD_PARTY_APPS + CORE_APPS + DOMAIN_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.RequestContextMiddleware",
    "core.middleware.AdminIPAllowlistMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates", CORE_TEMPLATE_DIR],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database configuration with optional external/legacy DB routing
DATABASES = {
    "default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
}

legacy_db_url = env("LEGACY_DATABASE_URL", default="").strip()
if legacy_db_url:
    DATABASES["legacy"] = env.db("LEGACY_DATABASE_URL")

LEGACY_DB_APPS = [app.strip() for app in env("LEGACY_DB_APPS") if app.strip()]
LEGACY_DB_ALLOW_MIGRATE = env("LEGACY_DB_ALLOW_MIGRATE")

DATABASE_ROUTERS = ["core.db_routers.DomainDatabaseRouter"]

# Cache (in-memory locally; override via REDIS_URL in production)
REDIS_URL = env("REDIS_URL", default="").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "portable-django-admin-cache",
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization
LANGUAGE_CODE = env("LANGUAGE_CODE")
TIME_ZONE = env("TIME_ZONE")
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "core.api.permissions.IsAdminStaff",
    ],
    "NUM_PROXIES": TRUSTED_PROXY_COUNT,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("API_THROTTLE_ANON"),
        "user": env("API_THROTTLE_USER"),
        "auth_token": env("API_THROTTLE_AUTH"),
    },
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Portable Django Admin API",
    "DESCRIPTION": (
        "REST API for Portable Django Admin Core and plug-and-play Domain Apps "
        "(Commerce, ERP). Includes Audit Logs, System Settings, Health Check, and Dashboard Summary."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "TAGS": [
        {"name": "System", "description": "Health check and runtime diagnostics"},
        {"name": "Core", "description": "Audit logs, system settings, and dashboard metrics"},
        {"name": "Commerce", "description": "Sample shopping mall domain (Categories, Products, Orders)"},
        {"name": "ERP", "description": "Sample ERP domain (Suppliers, Warehouses, Inventory Transactions)"},
    ],
}

# Django Unfold Theme & Navigation (sidebar is generated from registered models)
UNFOLD = build_unfold_settings(
    title=env("ADMIN_SITE_TITLE"),
    header=env("ADMIN_SITE_HEADER"),
    subheader=env("ADMIN_SITE_SUBHEADER"),
)

# Structured Logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}
