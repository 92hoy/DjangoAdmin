"""Core Django AppConfig."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Core Administration"

    def ready(self) -> None:
        # Ensure core admin registrations are loaded cleanly
        from core.admin import admin_views  # noqa: F401
