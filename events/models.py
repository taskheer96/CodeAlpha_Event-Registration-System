"""Event database model with relational integrity constraints and indexes."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Event(models.Model):
    """Represents a scheduled event that users can discover and register for."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"
        CANCELLED = "CANCELLED", "Cancelled"
        COMPLETED = "COMPLETED", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200, db_index=True)
    description = models.TextField()
    category = models.CharField(max_length=100, db_index=True)
    venue = models.CharField(max_length=200)
    location = models.CharField(max_length=200, db_index=True)
    start_datetime = models.DateTimeField(db_index=True)
    end_datetime = models.DateTimeField()
    registration_deadline = models.DateTimeField(db_index=True)
    capacity = models.PositiveIntegerField()
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="organized_events",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "events"
        ordering = ["start_datetime"]
        indexes = [
            models.Index(fields=["status", "start_datetime"], name="idx_events_status_start"),
            models.Index(fields=["category", "status"], name="idx_events_category_status"),
            models.Index(fields=["location", "status"], name="idx_events_location_status"),
            models.Index(fields=["organizer", "status"], name="idx_events_organizer_status"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_datetime__gt=F("start_datetime")),
                name="chk_event_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(registration_deadline__lte=F("start_datetime")),
                name="chk_event_deadline_lte_start",
            ),
            models.CheckConstraint(
                condition=Q(capacity__gte=1),
                name="chk_event_capacity_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"

    def clean(self) -> None:
        errors: dict[str, str] = {}

        if self.start_datetime and self.end_datetime:
            if self.end_datetime <= self.start_datetime:
                errors["end_datetime"] = "Event end time must be after start time."

        if self.registration_deadline and self.start_datetime:
            if self.registration_deadline > self.start_datetime:
                errors["registration_deadline"] = (
                    "Registration deadline cannot be after the event start time."
                )

        if self.capacity is not None and self.capacity < 1:
            errors["capacity"] = "Event capacity must be at least 1."
        elif self.pk and self.capacity is not None and not self._state.adding:
            confirmed = self.registrations.filter(
                status=self.registrations.model.Status.CONFIRMED
            ).count()
            if self.capacity < confirmed:
                errors["capacity"] = (
                    f"Capacity cannot be reduced below the current confirmed "
                    f"registration count ({confirmed})."
                )

        if errors:
            raise ValidationError(errors)

    @property
    def confirmed_registrations_count(self) -> int:
        if self.pk is None or self._state.adding:
            return 0
        annotated = getattr(self, "_confirmed_registrations", None)
        if annotated is not None:
            return annotated
        return self.registrations.filter(
            status=self.registrations.model.Status.CONFIRMED
        ).count()

    @property
    def available_seats(self) -> int:
        if self.capacity is None:
            return 0
        return max(0, self.capacity - self.confirmed_registrations_count)

    @property
    def is_full(self) -> bool:
        return self.available_seats == 0

    @property
    def is_registration_open(self) -> bool:
        now = timezone.now()
        return (
            self.status == self.Status.PUBLISHED
            and self.registration_deadline >= now
            and self.end_datetime > now
            and not self.is_full
        )
