"""Permissions ensuring users can only access their own registrations unless admin."""

from rest_framework.permissions import BasePermission


class IsRegistrationOwnerOrAdmin(BasePermission):
    """Allow access only to the registration owner or an ADMIN user."""

    message = "You do not have permission to access this registration."

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        return bool(user.is_admin_role or obj.user_id == user.id)
