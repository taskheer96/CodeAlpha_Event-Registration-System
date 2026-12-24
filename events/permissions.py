"""Permissions for event discovery and organizer-scoped event management."""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class EventPermission(BasePermission):
    """
    - SAFE_METHODS (GET/HEAD/OPTIONS): Publicly allowed for event discovery.
    - POST: Allowed only for active ORGANIZER or ADMIN users.
    - PUT/PATCH/DELETE: Allowed only for the event's organizer or ADMIN users.
    """

    message = "You do not have permission to perform this action on this event."

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True

        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and (user.is_admin_role or user.is_organizer_role)
        )

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in SAFE_METHODS:
            return True

        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False

        return bool(user.is_admin_role or obj.organizer_id == user.id)
