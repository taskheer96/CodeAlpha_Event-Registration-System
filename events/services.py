"""Service layer and reusable queries for event management operations."""

from django.db import transaction
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError

from events.models import Event
from registrations.models import Registration


class EventCompletedError(APIException):
    """Raised when attempting to cancel or delete an already completed event."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Completed events cannot be cancelled or deleted."
    default_code = "event_completed"


def annotated_events_queryset():
    """Return events with organizer preloaded and confirmed seat counts annotated."""
    return Event.objects.select_related("organizer").annotate(
        _confirmed_registrations=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.CONFIRMED),
            distinct=True,
        )
    )


@transaction.atomic
def create_event(*, organizer, validated_data: dict) -> Event:
    """Create a new event owned by the given organizer."""
    event = Event(organizer=organizer, **validated_data)
    event.full_clean()
    event.save()
    return event


@transaction.atomic
def update_event(*, event: Event, validated_data: dict) -> Event:
    """
    Update an event atomically while guarding capacity against concurrent
    registrations using row-level locking where supported.
    """
    locked_event = Event.objects.select_for_update().get(pk=event.pk)

    new_capacity = validated_data.get("capacity")
    if new_capacity is not None:
        confirmed_count = locked_event.registrations.filter(
            status=Registration.Status.CONFIRMED
        ).count()
        if new_capacity < confirmed_count:
            raise ValidationError(
                {
                    "capacity": (
                        f"Capacity cannot be reduced below the current confirmed "
                        f"registration count ({confirmed_count})."
                    )
                }
            )

    for attr, value in validated_data.items():
        setattr(locked_event, attr, value)

    locked_event.full_clean()
    locked_event.save()
    return locked_event


@transaction.atomic
def cancel_or_delete_event(*, event: Event) -> tuple[bool, Event | None]:
    """
    Preserve registration history when removing an event.

    Returns:
        (deleted, event):
        - (True, None) if the event was an empty DRAFT and safely deleted.
        - (False, locked_event) if the event was soft-cancelled (status -> CANCELLED).
    """
    locked_event = Event.objects.select_for_update().get(pk=event.pk)

    if locked_event.status == Event.Status.COMPLETED:
        raise EventCompletedError()

    has_registrations = locked_event.registrations.exists()
    if locked_event.status == Event.Status.DRAFT and not has_registrations:
        locked_event.delete()
        return True, None

    if locked_event.status != Event.Status.CANCELLED:
        locked_event.status = Event.Status.CANCELLED
        locked_event.save(update_fields=["status", "updated_at"])

    return False, locked_event
