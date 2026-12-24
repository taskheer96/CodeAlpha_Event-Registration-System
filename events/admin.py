"""Django Admin configuration for Events with organizer scoping and visual capacity metrics."""

from django.contrib import admin, messages
from django.utils.html import format_html

from events.models import Event
from events.services import annotated_events_queryset

_STATUS_BADGE_COLORS = {
    Event.Status.PUBLISHED: ("#dcfce7", "#166534"),
    Event.Status.DRAFT: ("#f1f5f9", "#475569"),
    Event.Status.CANCELLED: ("#fee2e2", "#b91c1c"),
    Event.Status.COMPLETED: ("#dbeafe", "#1d4ed8"),
}


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    """Administrative view for managing events and monitoring live seat capacity."""

    list_display = (
        "title",
        "category",
        "location",
        "organizer",
        "status_badge",
        "start_datetime",
        "capacity_bar",
        "available_seats_display",
    )
    list_filter = ("status", "category", "location", "start_datetime", "created_at")
    search_fields = (
        "title",
        "description",
        "venue",
        "location",
        "organizer__email",
        "organizer__username",
    )
    ordering = ("-start_datetime",)
    readonly_fields = (
        "id",
        "confirmed_count_display",
        "available_seats_display",
        "created_at",
        "updated_at",
    )
    date_hierarchy = "start_datetime"
    autocomplete_fields = ("organizer",)
    actions = ("publish_events", "cancel_events")

    fieldsets = (
        (
            "Event Details",
            {
                "fields": (
                    "id",
                    "title",
                    "description",
                    "category",
                    "status",
                    "organizer",
                )
            },
        ),
        (
            "Location & Schedule",
            {
                "fields": (
                    "venue",
                    "location",
                    "start_datetime",
                    "end_datetime",
                    "registration_deadline",
                )
            },
        ),
        (
            "Capacity & Statistics",
            {
                "fields": (
                    "capacity",
                    "confirmed_count_display",
                    "available_seats_display",
                )
            },
        ),
        ("Audit Timestamps", {"fields": ("created_at", "updated_at")}),
    )

    def get_queryset(self, request):
        qs = annotated_events_queryset()
        if request.user.is_superuser or getattr(request.user, "is_admin_role", False):
            return qs
        return qs.filter(organizer=request.user)

    def save_model(self, request, obj, form, change):
        if not change and not (request.user.is_superuser or request.user.is_admin_role):
            obj.organizer = request.user
        super().save_model(request, obj, form, change)

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            # Hide computed statistics and audit fields on the unsaved Add Event form
            return (
                (
                    "Event Details",
                    {
                        "fields": (
                            "title",
                            "description",
                            "category",
                            "status",
                            "organizer",
                        )
                    },
                ),
                (
                    "Location & Schedule",
                    {
                        "fields": (
                            "venue",
                            "location",
                            "start_datetime",
                            "end_datetime",
                            "registration_deadline",
                        )
                    },
                ),
                ("Capacity", {"fields": ("capacity",)}),
            )
        return super().get_fieldsets(request, obj)

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not (request.user.is_superuser or getattr(request.user, "is_admin_role", False)):
            readonly.append("organizer")
        return readonly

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

    @admin.display(description="Occupancy", ordering="_confirmed_registrations")
    def capacity_bar(self, obj):
        if obj.pk is None or obj.capacity is None:
            return "—"
        confirmed = obj.confirmed_registrations_count
        capacity = obj.capacity or 1
        pct = min(100, round((confirmed / capacity) * 100))
        bar_color = "#dc2626" if pct >= 100 else "#d97706" if pct >= 80 else "#16a34a"
        return format_html(
            '<div style="min-width:110px;">'
            '<div style="font-size:11px;margin-bottom:2px;font-weight:600;">{} / {} ({}%)</div>'
            '<div style="width:100%;height:6px;background:#e2e8f0;border-radius:999px;overflow:hidden;">'
            '<div style="width:{}%;height:100%;background:{};"></div>'
            '</div></div>',
            confirmed,
            obj.capacity,
            pct,
            pct,
            bar_color,
        )

    @admin.display(description="Confirmed", ordering="_confirmed_registrations")
    def confirmed_count_display(self, obj):
        if obj.pk is None:
            return "—"
        return obj.confirmed_registrations_count

    @admin.display(description="Seats Left")
    def available_seats_display(self, obj):
        if obj.pk is None or obj.capacity is None:
            return "—"
        return obj.available_seats

    @admin.action(description="Publish selected draft events")
    def publish_events(self, request, queryset):
        updated = queryset.filter(status=Event.Status.DRAFT).update(status=Event.Status.PUBLISHED)
        self.message_user(
            request,
            f"Published {updated} draft event(s).",
            level=messages.SUCCESS,
        )

    @admin.action(description="Cancel selected events (preserves registration history)")
    def cancel_events(self, request, queryset):
        updated = queryset.exclude(
            status__in=[Event.Status.CANCELLED, Event.Status.COMPLETED]
        ).update(status=Event.Status.CANCELLED)
        self.message_user(
            request,
            f"Soft-cancelled {updated} event(s). Registration history was preserved.",
            level=messages.WARNING,
        )
