"""Custom DRF permission classes for Portable Django Admin APIs."""

from rest_framework.permissions import BasePermission


class IsAdminStaff(BasePermission):
    """Allow access only to authenticated Django staff users."""

    message = "Staff administrator authentication is required."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and user.is_staff)
