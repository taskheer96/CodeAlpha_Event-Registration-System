"""Registration database model preserving full history and preventing duplicate active seats."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Registration(models.Model):
    """Links a user to an event with status tracking and audit history."""

    class Status(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmed"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="registrations",
    )
    event = models.ForeignKey(
        "events.Event",
        on_delete=models.PROTECT,
        related_name="registrations",
    )
    registration_date = models.DateTimeField(auto_now_add=True, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.CONFIRMED,
        db_index=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "registrations"
        ordering = ["-registration_date"]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_reg_user_status"),
            models.Index(fields=["event", "status"], name="idx_reg_event_status"),
            models.Index(fields=["user", "event", "status"], name="idx_reg_user_event_status"),
        ]
        constraints = [
            # Guarantee at the database level that a user can hold at most ONE active
            # (CONFIRMED) registration per event, while preserving CANCELLED history rows.
            models.UniqueConstraint(
                fields=["user", "event"],
                condition=Q(status="CONFIRMED"),
                name="unique_active_user_event_registration",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} -> {self.event.title} ({self.status})"
