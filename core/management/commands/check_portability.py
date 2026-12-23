"""Management command verifying portability and architectural decoupling invariants."""

from __future__ import annotations

import ast
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Check architectural decoupling, cookie isolation, and legacy DB safety."

    def handle(self, *args, **options) -> None:
        errors: list[str] = []
        warnings: list[str] = []
        core_dir = Path(settings.BASE_DIR) / "core"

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
                            forbidden_imports.append(f"{py_file.relative_to(settings.BASE_DIR)}:{node.lineno} -> import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module and (
                    node.module == "apps" or node.module.startswith("apps.")
                ):
                    forbidden_imports.append(f"{py_file.relative_to(settings.BASE_DIR)}:{node.lineno} -> from {node.module}")

        if forbidden_imports:
            errors.append(
                "Core module violates decoupling rule by importing domain apps:\n  - "
                + "\n  - ".join(forbidden_imports)
            )
        else:
            self.stdout.write(self.style.SUCCESS("[PASS] core/ has zero imports from apps/"))

        # 2. Verify DomainDatabaseRouter is active
        routers = getattr(settings, "DATABASE_ROUTERS", [])
        if "config.db_routers.DomainDatabaseRouter" in routers:
            self.stdout.write(self.style.SUCCESS("[PASS] DomainDatabaseRouter is configured"))
        else:
            warnings.append("DomainDatabaseRouter is not present in DATABASE_ROUTERS.")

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

        for warning in warnings:
            self.stdout.write(self.style.WARNING(f"[WARN] {warning}"))

        if errors:
            for err in errors:
                self.stderr.write(self.style.ERROR(f"[FAIL] {err}"))
            raise CommandError("Portability check failed.")

        self.stdout.write(self.style.SUCCESS("All portability checks passed!"))
