"""Commerce AppConfig registering pluggable dashboard widgets."""

from django.apps import AppConfig


class CommerceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.commerce"
    verbose_name = "Commerce (Sample Domain)"

    def ready(self) -> None:
        from apps.commerce.dashboard import register_commerce_widgets
        from apps.commerce.seed import seed_commerce_demo
        from core.rbac import register_role_rules
        from core.seed import demo_seed_registry

        register_commerce_widgets()
        demo_seed_registry.register("commerce", seed_commerce_demo)
        register_role_rules(
            "commerce", "CatalogEditor", (("commerce", "add"), ("commerce", "change"))
        )
