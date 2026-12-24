"""Django Admin configuration for the custom User model."""

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.utils.html import format_html

from accounts.models import User
from registrations.models import Registration

_ROLE_BADGE_COLORS = {
    User.Role.ADMIN: ("#fee2e2", "#b91c1c"),
    User.Role.ORGANIZER: ("#e0f2fe", "#0369a1"),
    User.Role.USER: ("#f1f5f9", "#475569"),
}


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Administrative interface for managing users, roles, and activity."""

    list_display = (
        "email",
        "username",
        "full_name_display",
        "role_badge",
        "is_active",
        "organized_events_count",
        "active_registrations_count",
        "date_joined",
    )
    list_filter = ("role", "is_active", "is_staff", "is_superuser", "date_joined")
    search_fields = ("email", "username", "first_name", "last_name")
    ordering = ("-date_joined",)
    readonly_fields = ("id", "date_joined", "last_login")
    actions = ("promote_to_organizer", "deactivate_accounts")

    fieldsets = (
        ("Credentials", {"fields": ("id", "email", "username", "password")}),
        ("Personal Information", {"fields": ("first_name", "last_name")}),
        (
            "Role & Permissions",
            {
                "fields": (
                    "role",
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Important Dates", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "username",
                    "first_name",
                    "last_name",
                    "role",
                    "password1",
                    "password2",
                    "is_active",
                    "is_staff",
                ),
            },
        ),
    )

    def get_queryset(self, request):
        qs = (
            super()
            .get_queryset(request)
            .annotate(
                _organized_events=Count("organized_events", distinct=True),
                _active_registrations=Count(
                    "registrations",
                    filter=Q(registrations__status=Registration.Status.CONFIRMED),
                    distinct=True,
                ),
            )
        )
        # Prevent non-admin staff from enumerating other users' emails via list or autocomplete.
        if request.user.is_superuser or getattr(request.user, "is_admin_role", False):
            return qs
        return qs.filter(pk=request.user.pk)

    def get_search_results(self, request, queryset, search_term):
        queryset, use_distinct = super().get_search_results(request, queryset, search_term)
        if not (request.user.is_superuser or getattr(request.user, "is_admin_role", False)):
            queryset = queryset.filter(pk=request.user.pk)
        return queryset, use_distinct

    @admin.display(description="Name")
    def full_name_display(self, obj) -> str:
        return obj.full_name

    @admin.display(description="Role", ordering="role")
    def role_badge(self, obj):
        bg, fg = _ROLE_BADGE_COLORS.get(obj.role, ("#f1f5f9", "#475569"))
        return format_html(
            '<span style="display:inline-block;padding:2px 9px;border-radius:999px;'
            'font-size:11px;font-weight:700;background:{};color:{};">{}</span>',
            bg,
            fg,
            obj.get_role_display(),
        )

    @admin.display(description="Events Organized", ordering="_organized_events")
    def organized_events_count(self, obj) -> int:
        return getattr(obj, "_organized_events", 0)

    @admin.display(description="Active Registrations", ordering="_active_registrations")
    def active_registrations_count(self, obj) -> int:
        return getattr(obj, "_active_registrations", 0)

    @admin.action(description="Promote selected users to Organizer")
    def promote_to_organizer(self, request, queryset):
        if not getattr(request.user, "is_admin_role", False):
            raise PermissionDenied("Only administrators can promote user roles.")
        updated = (
            queryset.exclude(role=User.Role.ADMIN)
            .exclude(is_superuser=True)
            .update(role=User.Role.ORGANIZER)
        )
        self.message_user(
            request,
            f"Promoted {updated} user(s) to Organizer role.",
            level=messages.SUCCESS,
        )

    @admin.action(description="Deactivate selected user accounts")
    def deactivate_accounts(self, request, queryset):
        if not getattr(request.user, "is_admin_role", False):
            raise PermissionDenied("Only administrators can deactivate accounts.")
        updated = (
            queryset.exclude(pk=request.user.pk)
            .exclude(is_superuser=True)
            .update(is_active=False)
        )
        self.message_user(
            request,
            f"Deactivated {updated} account(s). Your own account and superusers were kept active.",
            level=messages.WARNING,
        )
