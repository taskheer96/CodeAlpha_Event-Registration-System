"""Serializers for listing, inspecting, creating, and updating events."""

from django.utils import timezone
from rest_framework import serializers

from accounts.serializers import UserSummarySerializer
from events.models import Event


class _BaseEventReadSerializer(serializers.ModelSerializer):
    """Shared read-only metadata and availability fields for event representations."""

    organizer = UserSummarySerializer(read_only=True)
    confirmed_registrations = serializers.IntegerField(
        source="confirmed_registrations_count", read_only=True
    )
    available_seats = serializers.IntegerField(read_only=True)
    is_full = serializers.BooleanField(read_only=True)
    is_registration_open = serializers.BooleanField(read_only=True)


class EventListSerializer(_BaseEventReadSerializer):
    """Compact event representation for paginated listings."""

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
            "confirmed_registrations",
            "available_seats",
            "is_full",
            "is_registration_open",
            "status",
            "organizer",
            "created_at",
        )
        read_only_fields = fields


class EventDetailSerializer(_BaseEventReadSerializer):
    """Complete event details including description, organizer metadata, and availability."""

    class Meta:
        model = Event
        fields = (
            "id",
            "title",
            "description",
            "category",
            "venue",
            "location",
            "start_datetime",
            "end_datetime",
            "registration_deadline",
            "capacity",
            "confirmed_registrations",
            "available_seats",
            "is_full",
            "is_registration_open",
            "status",
            "organizer",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class EventWriteSerializer(serializers.ModelSerializer):
    """Input serializer for creating and updating events with strict domain validation."""

    class Meta:
        model = Event
        fields = (
            "id",
            "title",
            "description",
            "category",
            "venue",
            "location",
            "start_datetime",
            "end_datetime",
            "registration_deadline",
            "capacity",
            "status",
        )
        read_only_fields = ("id",)

    def validate_title(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise serializers.ValidationError("Event title must be at least 3 characters long.")
        return cleaned

    def validate_description(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Event description cannot be blank.")
        if len(cleaned) > 10000:
            raise serializers.ValidationError(
                "Event description must be 10,000 characters or fewer."
            )
        return cleaned

    def validate_category(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Category cannot be blank.")
        return cleaned

    def validate_venue(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Venue cannot be blank.")
        return cleaned

    def validate_location(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Location cannot be blank.")
        return cleaned

    def validate_capacity(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Event capacity must be at least 1.")
        return value

    def validate(self, attrs: dict) -> dict:
        instance = self.instance

        start_datetime = attrs.get(
            "start_datetime", instance.start_datetime if instance else None
        )
        end_datetime = attrs.get(
            "end_datetime", instance.end_datetime if instance else None
        )
        registration_deadline = attrs.get(
            "registration_deadline",
            instance.registration_deadline if instance else None,
        )
        capacity = attrs.get("capacity", instance.capacity if instance else None)
        status_value = attrs.get("status", instance.status if instance else Event.Status.DRAFT)

        errors: dict[str, str] = {}

        if start_datetime and end_datetime and end_datetime <= start_datetime:
            errors["end_datetime"] = "Event end time must be after start time."

        if (
            registration_deadline
            and start_datetime
            and registration_deadline > start_datetime
        ):
            errors["registration_deadline"] = (
                "Registration deadline cannot be after the event start time."
            )

        # On creation, disallow scheduling a brand-new event entirely in the past
        if instance is None:
            now = timezone.now()
            if start_datetime and start_datetime <= now and status_value != Event.Status.COMPLETED:
                errors["start_datetime"] = "New event start time must be in the future."
            if registration_deadline and registration_deadline <= now and status_value == Event.Status.PUBLISHED:
                errors["registration_deadline"] = (
                    "Registration deadline for a new published event must be in the future."
                )

        # Prevent lowering capacity below existing confirmed registrations
        if instance is not None and capacity is not None:
            confirmed = instance.confirmed_registrations_count
            if capacity < confirmed:
                errors["capacity"] = (
                    f"Capacity cannot be reduced below the current confirmed "
                    f"registration count ({confirmed})."
                )

        # Enforce safe event lifecycle status transitions
        if instance is not None and "status" in attrs:
            new_status = attrs["status"]
            if instance.status == Event.Status.COMPLETED and new_status != Event.Status.COMPLETED:
                errors["status"] = "Completed events cannot be reopened or changed to another status."
            elif (
                instance.status == Event.Status.PUBLISHED
                and new_status == Event.Status.DRAFT
                and instance.confirmed_registrations_count > 0
            ):
                errors["status"] = (
                    "Published events with confirmed registrations cannot be reverted to draft. "
                    "Cancel the event instead."
                )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs
