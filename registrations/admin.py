"""Django Admin configuration for Registrations with filters, badges, and safe bulk actions."""

from django.contrib import admin, messages
from django.utils.html import format_html

from registrations.models import Registration

_STATUS_BADGE_COLORS = {
    Registration.Status.CONFIRMED: ("#dcfce7", "#166534"),
    Registration.Status.CANCELLED: ("#fee2e2", "#b91c1c"),
}


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    """Administrative view for monitoring event registrations."""

    list_display = (
        "short_id",
        "user",
        "event",
        "status_badge",
        "registration_date",
        "updated_at",
    )
    list_filter = ("status", "event", "event__category", "registration_date")
    search_fields = (
        "user__email",
        "user__username",
        "user__first_name",
        "user__last_name",
        "event__title",
        "event__location",
    )
    ordering = ("-registration_date",)
    readonly_fields = ("id", "registration_date", "updated_at")
    autocomplete_fields = ("user", "event")
    date_hierarchy = "registration_date"
    actions = ("cancel_selected_registrations",)

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("user", "event", "event__organizer")
        if request.user.is_superuser or getattr(request.user, "is_admin_role", False):
            return qs
        # Organizers only see registrations for their own events
        return qs.filter(event__organizer=request.user)

    @admin.display(description="Reference")
    def short_id(self, obj) -> str:
        return str(obj.id).split("-")[0].upper()

    @admin.display(description="Status", ordering="status")
    def status_badge(self, obj):
        bg, fg = _STATUS_BADGE_COLORS.get(obj.status, ("#f1f5f9", "#475569"))
        return format_html(
            '<span style="display:inline-block;padding:2px 9px;border-radius:999px;'
            'font-size:11px;font-weight:700;background:{};color:{};">{}</span>',
            bg,
            fg,
            obj.get_status_display(),
        )

    @admin.action(description="Cancel selected registrations (preserves history)")
    def cancel_selected_registrations(self, request, queryset):
        updated = queryset.filter(status=Registration.Status.CONFIRMED).update(
            status=Registration.Status.CANCELLED
        )
        self.message_user(
            request,
            f"Cancelled {updated} registration(s) and released their reserved seats.",
            level=messages.SUCCESS,
        )
