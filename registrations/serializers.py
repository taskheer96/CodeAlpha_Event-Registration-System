"""Serializers for registration records."""

from rest_framework import serializers

from accounts.serializers import UserSummarySerializer
from events.models import Event
from registrations.models import Registration


class RegistrationEventSummarySerializer(serializers.ModelSerializer):
    """Compact event metadata embedded in registration responses."""

    organizer = UserSummarySerializer(read_only=True)
    available_seats = serializers.IntegerField(read_only=True)

    class Meta:
        model = Event
        fields = (
            "id",
            "title",
            "category",
            "venue",
            "location",
            "start_datetime",
            "end_datetime",
            "registration_deadline",
            "capacity",
            "available_seats",
            "status",
            "organizer",
        )
        read_only_fields = fields


class RegistrationSerializer(serializers.ModelSerializer):
    """Full registration representation including user, event summary, and cancellation flag."""

    user = UserSummarySerializer(read_only=True)
    event = RegistrationEventSummarySerializer(read_only=True)
    is_event_cancelled = serializers.SerializerMethodField()

    class Meta:
        model = Registration
        fields = (
            "id",
            "user",
            "event",
            "status",
            "is_event_cancelled",
            "registration_date",
            "updated_at",
        )
        read_only_fields = fields

    def get_is_event_cancelled(self, obj) -> bool:
        return obj.event.status == Event.Status.CANCELLED
