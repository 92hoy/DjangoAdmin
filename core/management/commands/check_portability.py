"""Management command verifying portability and architectural decoupling invariants."""

from __future__ import annotations

import ast
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.test import RequestFactory

import core
from core.admin.navigation import build_sidebar
from core.conf import TEMPLATE_DIR
from core.domains import get_domain_app_labels, get_domain_models

ROUTER_PATHS = {"core.db_routers.DomainDatabaseRouter", "config.db_routers.DomainDatabaseRouter"}


def find_hardcoded_admin_urls(directory: Path) -> list[str]:
    """Locate string literals/links starting with /admin/, which break under another prefix."""
    found: list[str] = []
    for path in sorted(directory.rglob("*.py")):
        if "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and (
                node.value.startswith("/admin/") and node.value != "/admin/"
            ):
                found.append(f"{path}:{node.lineno}")
    for path in sorted(directory.rglob("*.html")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if 'href="/admin/' in line:
                found.append(f"{path}:{number}")
    return found


class Command(BaseCommand):
    help = "Check architectural decoupling, cookie isolation, and legacy DB safety."

    def handle(self, *args, **options) -> None:
        errors: list[str] = []
        warnings: list[str] = []
        core_dir = Path(core.__file__).resolve().parent

        # 1. Verify `core/` never imports from `apps.*`
        forbidden_imports: list[str] = []
        for py_file in sorted(core_dir.rglob("*.py")):
            if "migrations" in py_file.parts:
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name == "apps" or alias.name.startswith("apps."):
                            forbidden_imports.append(f"{py_file.relative_to(core_dir.parent)}:{node.lineno} -> import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module and (
                    node.module == "apps" or node.module.startswith("apps.")
                ):
                    forbidden_imports.append(f"{py_file.relative_to(core_dir.parent)}:{node.lineno} -> from {node.module}")

        if forbidden_imports:
            errors.append(
                "Core module violates decoupling rule by importing domain apps:\n  - "
                + "\n  - ".join(forbidden_imports)
            )
        else:
            self.stdout.write(self.style.SUCCESS("[PASS] core/ has zero imports from apps/"))

        # 2. Verify DomainDatabaseRouter is active
        routers = getattr(settings, "DATABASE_ROUTERS", [])
        if ROUTER_PATHS.intersection(routers):
            self.stdout.write(self.style.SUCCESS("[PASS] DomainDatabaseRouter is configured"))
        elif "legacy" in settings.DATABASES:
            errors.append("A `legacy` database is configured but DomainDatabaseRouter is not in DATABASE_ROUTERS.")
        else:
            self.stdout.write(self.style.SUCCESS("[PASS] Single database mode (no router needed)"))

        # 3. Verify legacy migration safety lock
        if getattr(settings, "LEGACY_DB_ALLOW_MIGRATE", False):
            warnings.append("LEGACY_DB_ALLOW_MIGRATE is True! Migrations may alter your external/legacy database.")
        else:
            self.stdout.write(self.style.SUCCESS("[PASS] LEGACY_DB_ALLOW_MIGRATE is safely disabled (False)"))

        # 4. Verify custom cookie names for collision-free embedding
        if settings.SESSION_COOKIE_NAME == "sessionid":
            warnings.append("SESSION_COOKIE_NAME uses Django default 'sessionid'; customize to avoid collisions.")
        else:
            self.stdout.write(self.style.SUCCESS(f"[PASS] Custom SESSION_COOKIE_NAME='{settings.SESSION_COOKIE_NAME}'"))

        if settings.CSRF_COOKIE_NAME == "csrftoken":
            warnings.append("CSRF_COOKIE_NAME uses Django default 'csrftoken'; customize to avoid collisions.")
        else:
            self.stdout.write(self.style.SUCCESS(f"[PASS] Custom CSRF_COOKIE_NAME='{settings.CSRF_COOKIE_NAME}'"))

        # 5. Verify production secret key hygiene when DEBUG is False
        if not settings.DEBUG and (
            settings.SECRET_KEY.startswith("dev-only-") or len(settings.SECRET_KEY) < 50
        ):
            errors.append("Insecure SECRET_KEY detected while DEBUG=False (requires 50+ random chars).")

        # 6. Verify IP allowlist configuration status
        allowed_ips = list(getattr(settings, "ADMIN_ALLOWED_IPS", []) or [])
        if allowed_ips:
            self.stdout.write(self.style.SUCCESS(f"[PASS] ADMIN_ALLOWED_IPS active ({len(allowed_ips)} entries)"))
        elif not settings.DEBUG:
            warnings.append("ADMIN_ALLOWED_IPS is empty; consider restricting admin/API access by IP/CIDR in production.")
        else:
            self.stdout.write(self.style.SUCCESS("[PASS] ADMIN_ALLOWED_IPS disabled in local/dev mode"))

        # 7. Verify API token app is installed
        if "rest_framework.authtoken" in settings.INSTALLED_APPS:
            self.stdout.write(self.style.SUCCESS("[PASS] rest_framework.authtoken is installed"))
        else:
            warnings.append("rest_framework.authtoken is not in INSTALLED_APPS; token auth endpoints will fail.")

        self._check_attached_apps(core_dir, errors, warnings)

        for warning in warnings:
            self.stdout.write(self.style.WARNING(f"[WARN] {warning}"))

        if errors:
            for err in errors:
                self.stderr.write(self.style.ERROR(f"[FAIL] {err}"))
            raise CommandError("Portability check failed.")

        self.stdout.write(self.style.SUCCESS("All portability checks passed!"))

    def _check_attached_apps(self, core_dir: Path, errors: list[str], warnings: list[str]) -> None:
        """Checks that depend on what is actually installed in this project."""
        # 8. Links must follow the configured admin prefix
        directories = [core_dir, *(Path(apps.get_app_config(label).path) for label in get_domain_app_labels())]
        hardcoded = [hit for directory in directories for hit in find_hardcoded_admin_urls(directory)]
        if hardcoded:
            errors.append("Hard-coded /admin/ URLs (use reverse()):\n  - " + "\n  - ".join(hardcoded))
        else:
            self.stdout.write(self.style.SUCCESS("[PASS] No hard-coded /admin/ URLs"))

        # 9. The dashboard template must win over Unfold's
        template_dirs = {Path(d).resolve() for engine in settings.TEMPLATES for d in engine.get("DIRS", [])}
        if TEMPLATE_DIR in template_dirs:
            self.stdout.write(self.style.SUCCESS("[PASS] Core dashboard template is configured"))
        else:
            warnings.append("core.conf.TEMPLATE_DIR is not in TEMPLATES DIRS; the dashboard will not be shown.")

        # 10. Apps routed to the legacy DB must exist and must not be managed by Django
        installed = {config.label for config in apps.get_app_configs()}
        for label in getattr(settings, "LEGACY_DB_APPS", []):
            if label not in installed:
                errors.append(f"LEGACY_DB_APPS contains '{label}', which is not an installed app label.")
                continue
            managed = [m.__name__ for m in apps.get_app_config(label).get_models() if m._meta.managed]
            if managed:
                warnings.append(f"Legacy app '{label}' has models without managed=False: {', '.join(managed)}")
        if getattr(settings, "LEGACY_DB_APPS", []) and "legacy" not in settings.DATABASES:
            errors.append("LEGACY_DB_APPS is set but LEGACY_DATABASE_URL is empty.")

        # 11. The sidebar must build with the installed apps and user model
        request = RequestFactory().get("/")
        request.user = get_user_model()(is_active=True, is_staff=True, is_superuser=True)
        try:
            build_sidebar(request)
        except Exception as exc:
            errors.append(f"Sidebar failed to build: {exc!r}")
        else:
            total = sum(len(models) for models in get_domain_models().values())
            self.stdout.write(self.style.SUCCESS(f"[PASS] Sidebar builds ({total} domain models)"))
