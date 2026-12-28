"""Custom DRF permission classes for Portable Django Admin APIs."""

from rest_framework.permissions import BasePermission, DjangoModelPermissions


class IsAdminStaff(BasePermission):
    """Allow access only to authenticated Django staff users."""

    message = "Staff administrator authentication is required."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and user.is_staff)


class StaffModelPermissions(DjangoModelPermissions):
    """Apply the same per-model permissions as the admin UI, for staff users only.

    Django's own class lets any authenticated user read, so `view` is required here too.
    """

    message = "You do not have permission to perform this action."
    perms_map = {
        **DjangoModelPermissions.perms_map,
        "GET": ["%(app_label)s.view_%(model_name)s"],
        "HEAD": ["%(app_label)s.view_%(model_name)s"],
        "OPTIONS": ["%(app_label)s.view_%(model_name)s"],
    }

    def has_permission(self, request, view) -> bool:
        return IsAdminStaff().has_permission(request, view) and super().has_permission(request, view)
