"""Role-based DRF permission classes for accounts and shared authorization."""

from rest_framework.permissions import BasePermission


class IsActiveAuthenticated(BasePermission):
    """Ensure the user is both authenticated and active."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class IsAdminRole(BasePermission):
    """Allow access only to active users with ADMIN role or superuser flag."""

    message = "Administrator privileges are required to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.is_admin_role
        )


class IsOrganizerOrAdmin(BasePermission):
    """Allow access only to active ORGANIZER or ADMIN users."""

    message = "Organizer or administrator privileges are required to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and (user.is_admin_role or user.is_organizer_role)
        )
