"""Transactional service layer for race-condition-safe event registration and cancellation."""

import time
from collections.abc import Callable
from typing import TypeVar

from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from events.models import Event
from registrations.exceptions import (
    DuplicateRegistrationError,
    EventFullError,
    EventNotAvailableError,
    RegistrationAlreadyCancelledError,
    RegistrationDeadlinePassedError,
)
from registrations.models import Registration

_SQLITE_LOCK_RETRIES = 10
_SQLITE_RETRY_DELAY = 0.05
_T = TypeVar("_T")


def _run_with_sqlite_retry(operation: Callable[[], _T]) -> _T:
    """
    Retry transient SQLite write-lock errors with linear backoff.
    On PostgreSQL (row-level SELECT ... FOR UPDATE), executes once without retrying.
    """
    last_error: OperationalError | None = None

    for attempt in range(_SQLITE_LOCK_RETRIES):
        try:
            return operation()
        except OperationalError as exc:
            if connection.vendor == "sqlite" and "locked" in str(exc).lower():
                last_error = exc
                time.sleep(_SQLITE_RETRY_DELAY * (attempt + 1))
                continue
            raise

    if last_error is not None:
        raise last_error
    raise RuntimeError("Unexpected retry loop termination.")


def _acquire_event_lock(event_id) -> Event:
    """
    Acquire an exclusive lock on the Event row inside an active atomic transaction.

    - PostgreSQL: Uses SELECT ... FOR UPDATE row-level locking.
    - SQLite: Performs a no-op write on the row to force an immediate write lock,
      preventing concurrent DEFERRED read-then-write race conditions.
    """
    if connection.vendor == "sqlite":
        updated = Event.objects.filter(pk=event_id).update(updated_at=F("updated_at"))
        if not updated:
            raise NotFound("Event not found.")
        return Event.objects.select_related("organizer").get(pk=event_id)

    try:
        return Event.objects.select_for_update().select_related("organizer").get(pk=event_id)
    except Event.DoesNotExist as exc:
        raise NotFound("Event not found.") from exc


def register_user_for_event(*, user, event_id) -> Registration:
    """
    Atomically register an authenticated active user for an event.

    Enforces:
    - Active user account
    - Event existence and PUBLISHED status
    - Registration deadline not passed and event not ended
    - No duplicate active (CONFIRMED) registration
    - Available seat capacity under concurrency
    - Re-registration after prior cancellation (preserves CANCELLED history row)
    """
    if not (user and user.is_authenticated and user.is_active):
        raise PermissionDenied("An active authenticated account is required to register.")

    def _register() -> Registration:
        with transaction.atomic():
            event = _acquire_event_lock(event_id)
            now = timezone.now()

            if event.status == Event.Status.CANCELLED:
                raise EventNotAvailableError("This event has been cancelled.")
            if event.status == Event.Status.COMPLETED:
                raise EventNotAvailableError("This event has already been completed.")
            if event.status != Event.Status.PUBLISHED:
                raise EventNotAvailableError(
                    "Registration is only open for published events."
                )

            if event.end_datetime <= now:
                raise EventNotAvailableError("This event has already ended.")

            if event.registration_deadline < now:
                raise RegistrationDeadlinePassedError()

            already_registered = Registration.objects.filter(
                user=user,
                event=event,
                status=Registration.Status.CONFIRMED,
            ).exists()
            if already_registered:
                raise DuplicateRegistrationError()

            confirmed_count = Registration.objects.filter(
                event=event,
                status=Registration.Status.CONFIRMED,
            ).count()
            if confirmed_count >= event.capacity:
                raise EventFullError()

            try:
                registration = Registration.objects.create(
                    user=user,
                    event=event,
                    status=Registration.Status.CONFIRMED,
                )
            except IntegrityError as exc:
                raise DuplicateRegistrationError() from exc

            # Attach already-loaded relations and exact lock-consistent count
            # to avoid an extra post-commit query.
            event._confirmed_registrations = confirmed_count + 1
            registration.user = user
            registration.event = event
            return registration

    return _run_with_sqlite_retry(_register)


def cancel_registration(*, user, registration_id) -> Registration:
    """
    Atomically cancel a CONFIRMED registration, releasing the seat while
    preserving the registration record as historical data.
    """
    if not (user and user.is_authenticated and user.is_active):
        raise PermissionDenied("An active authenticated account is required.")

    def _cancel() -> Registration:
        with transaction.atomic():
            if connection.vendor == "sqlite":
                existing = (
                    Registration.objects.select_related("event")
                    .filter(pk=registration_id)
                    .first()
                )
                if existing is None:
                    raise NotFound("Registration not found.")
                _acquire_event_lock(existing.event_id)
                registration = (
                    Registration.objects.select_related("user", "event", "event__organizer")
                    .get(pk=registration_id)
                )
            else:
                try:
                    registration = (
                        Registration.objects.select_for_update()
                        .select_related("user", "event", "event__organizer")
                        .get(pk=registration_id)
                    )
                except Registration.DoesNotExist as exc:
                    raise NotFound("Registration not found.") from exc
                # Lock the parent event row consistently to coordinate seat counts
                _acquire_event_lock(registration.event_id)

            if not (user.is_admin_role or registration.user_id == user.id):
                raise PermissionDenied("You can only cancel your own registrations.")

            if registration.status == Registration.Status.CANCELLED:
                raise RegistrationAlreadyCancelledError()

            registration.status = Registration.Status.CANCELLED
            registration.save(update_fields=["status", "updated_at"])
            registration.event._confirmed_registrations = Registration.objects.filter(
                event=registration.event,
                status=Registration.Status.CONFIRMED,
            ).count()
            return registration

    return _run_with_sqlite_retry(_cancel)
