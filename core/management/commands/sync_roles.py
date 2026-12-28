"""Management command to idempotently synchronize declarative RBAC role presets."""

from __future__ import annotations

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db.models import Q

from core.domains import get_domain_app_labels
from core.rbac import DOMAIN, get_role_presets


class Command(BaseCommand):
    help = "Idempotently create/update Django Groups from core.rbac.ROLE_PRESETS."

    def handle(self, *args, **options) -> None:
        all_permissions = Permission.objects.select_related("content_type")

        domain_labels = get_domain_app_labels()

        for preset in get_role_presets():
            group, created = Group.objects.get_or_create(name=preset.name)
            query = Q()
            for app_label, action in preset.rules:
                if app_label == "*" and action == "*":
                    query = Q()
                    matched = all_permissions
                    break
                cond = Q()
                if app_label == DOMAIN:
                    cond &= Q(content_type__app_label__in=domain_labels)
                elif app_label != "*":
                    cond &= Q(content_type__app_label=app_label)
                if action != "*":
                    cond &= Q(codename__startswith=f"{action}_")
                query |= cond
            else:
                matched = all_permissions.filter(query) if query else Permission.objects.none()

            group.permissions.set(matched)
            verb = "Created" if created else "Updated"
            self.stdout.write(
                self.style.SUCCESS(f"{verb} role '{preset.name}' with {group.permissions.count()} permissions.")
            )
