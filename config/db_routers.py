"""Database router supporting seamless attachment to existing/legacy databases.

How it works:
- Admin Core tables (`core`, `auth`, `admin`, `contenttypes`, `sessions`) always
  live on the `default` database alias so attaching to an existing service never
  pollutes the host database schema.
- Any Django app label listed in `settings.LEGACY_DB_APPS` is automatically routed
  to the `legacy` database alias (when configured in `settings.DATABASES`).
- Migrations targeting `legacy` are strictly blocked unless
  `settings.LEGACY_DB_ALLOW_MIGRATE = True`.
"""

from __future__ import annotations

from django.conf import settings


class DomainDatabaseRouter:
    """Route legacy domain apps to an external database alias safely."""

    LEGACY_ALIAS = "legacy"
    DEFAULT_ALIAS = "default"

    @property
    def _legacy_enabled(self) -> bool:
        return self.LEGACY_ALIAS in settings.DATABASES

    @property
    def _legacy_apps(self) -> set[str]:
        return set(getattr(settings, "LEGACY_DB_APPS", []))

    def _alias_for_app(self, app_label: str) -> str | None:
        if self._legacy_enabled and app_label in self._legacy_apps:
            return self.LEGACY_ALIAS
        return None

    def db_for_read(self, model, **hints) -> str:
        """Direct reads for legacy apps to the legacy DB alias."""
        alias = self._alias_for_app(model._meta.app_label)
        return alias or self.DEFAULT_ALIAS

    def db_for_write(self, model, **hints) -> str:
        """Direct writes for legacy apps to the legacy DB alias."""
        alias = self._alias_for_app(model._meta.app_label)
        return alias or self.DEFAULT_ALIAS

    def allow_relation(self, obj1, obj2, **hints) -> bool | None:
        """Allow relations when both objects reside in the same database."""
        db1 = self._alias_for_app(obj1._meta.app_label) or self.DEFAULT_ALIAS
        db2 = self._alias_for_app(obj2._meta.app_label) or self.DEFAULT_ALIAS
        return db1 == db2

    def allow_migrate(
        self,
        db: str,
        app_label: str,
        model_name: str | None = None,
        **hints,
    ) -> bool | None:
        """Protect legacy databases from accidental schema migrations."""
        is_legacy_app = app_label in self._legacy_apps

        if db == self.LEGACY_ALIAS:
            if not getattr(settings, "LEGACY_DB_ALLOW_MIGRATE", False):
                return False
            return is_legacy_app

        if is_legacy_app and self._legacy_enabled:
            return False

        return None
