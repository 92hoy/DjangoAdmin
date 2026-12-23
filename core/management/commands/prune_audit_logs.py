"""Management command for safe audit log retention pruning."""

from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.models import AdminAuditLog


class Command(BaseCommand):
    help = "Delete AdminAuditLog records older than N days (supports --dry-run)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--days",
            type=int,
            default=90,
            help="Retention window in days. Logs older than this are pruned (default: 90).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report how many logs would be deleted without modifying the database.",
        )

    def handle(self, *args, **options) -> None:
        days: int = options["days"]
        dry_run: bool = options["dry_run"]
        if days < 1:
            raise CommandError("--days must be a positive integer.")

        cutoff = timezone.now() - timedelta(days=days)
        qs = AdminAuditLog.objects.filter(created_at__lt=cutoff)
        count = qs.count()

        if dry_run:
            self.stdout.write(
                self.style.WARNING(f"[DRY RUN] {count} audit log(s) older than {days} days would be deleted.")
            )
            return

        deleted, _ = qs.delete()
        self.stdout.write(
            self.style.SUCCESS(f"Pruned {deleted} audit log(s) older than {days} days (before {cutoff.date()}).")
        )
