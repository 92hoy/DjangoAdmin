"""ERP AppConfig registering pluggable dashboard widgets."""

from django.apps import AppConfig


class ErpConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.erp"
    verbose_name = "ERP (Sample Domain)"

    def ready(self) -> None:
        from apps.erp.dashboard import register_erp_widgets
        from apps.erp.seed import seed_erp_demo
        from core.seed import demo_seed_registry

        register_erp_widgets()
        demo_seed_registry.register("erp", seed_erp_demo)
