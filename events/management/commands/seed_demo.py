"""Management command to seed realistic demo data for local exploration and reviews."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from events.models import Event
from registrations.models import Registration


class Command(BaseCommand):
    help = "Create idempotent sample organizer, attendee, events, and registrations for local demo."

    def handle(self, *args, **options):
        now = timezone.now()

        organizer, org_created = User.objects.get_or_create(
            email="organizer.demo@example.com",
            defaults={
                "username": "demo_organizer",
                "first_name": "Priya",
                "last_name": "Nair",
                "role": User.Role.ORGANIZER,
            },
        )
        if org_created:
            organizer.set_password("DemoOrg!2026")
            organizer.save(update_fields=["password"])

        attendee, user_created = User.objects.get_or_create(
            email="attendee.demo@example.com",
            defaults={
                "username": "demo_attendee",
                "first_name": "Rohan",
                "last_name": "Verma",
                "role": User.Role.USER,
            },
        )
        if user_created:
            attendee.set_password("DemoUser!2026")
            attendee.save(update_fields=["password"])

        demo_events = [
            {
                "title": "Python Backend Architecture Summit",
                "description": (
                    "Deep-dive sessions on Django REST Framework, PostgreSQL query tuning, "
                    "transaction locking, and API security."
                ),
                "category": "Technology",
                "venue": "Grand Tech Auditorium",
                "location": "Bengaluru",
                "start_datetime": now + timedelta(days=14),
                "end_datetime": now + timedelta(days=14, hours=7),
                "registration_deadline": now + timedelta(days=12),
                "capacity": 60,
                "status": Event.Status.PUBLISHED,
            },
            {
                "title": "Cloud-Native Security Workshop",
                "description": (
                    "Hands-on lab covering JWT lifecycle, zero-trust API gateways, "
                    "rate limiting, and OWASP API Top 10 mitigations."
                ),
                "category": "Security",
                "venue": "Innovation Lab 3B",
                "location": "Hyderabad",
                "start_datetime": now + timedelta(days=21),
                "end_datetime": now + timedelta(days=21, hours=4),
                "registration_deadline": now + timedelta(days=18),
                "capacity": 30,
                "status": Event.Status.PUBLISHED,
            },
            {
                "title": "PostgreSQL Internals & Indexing Bootcamp",
                "description": (
                    "Understand MVCC, B-tree and GIN indexes, row-level locks, "
                    "and preventing race conditions under high write traffic."
                ),
                "category": "Database",
                "venue": "Civic Convention Center",
                "location": "Mumbai",
                "start_datetime": now + timedelta(days=30),
                "end_datetime": now + timedelta(days=30, hours=5),
                "registration_deadline": now + timedelta(days=27),
                "capacity": 25,
                "status": Event.Status.PUBLISHED,
            },
            {
                "title": "Open Source Maintainers Meetup",
                "description": "Draft community meetup for maintainers planning Q1 sprints.",
                "category": "Community",
                "venue": "Co-Work Hub",
                "location": "Pune",
                "start_datetime": now + timedelta(days=45),
                "end_datetime": now + timedelta(days=45, hours=3),
                "registration_deadline": now + timedelta(days=40),
                "capacity": 40,
                "status": Event.Status.DRAFT,
            },
        ]

        created_events = 0
        for spec in demo_events:
            event, created = Event.objects.get_or_create(
                title=spec["title"],
                organizer=organizer,
                defaults=spec,
            )
            if created:
                created_events += 1
            if spec["title"] == "Python Backend Architecture Summit":
                if not Registration.objects.filter(
                    user=attendee,
                    event=event,
                    status=Registration.Status.CONFIRMED,
                ).exists():
                    Registration.objects.create(
                        user=attendee,
                        event=event,
                        status=Registration.Status.CONFIRMED,
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready ({created_events} new event(s) created). "
                "Demo credentials (local use only): "
                "organizer.demo@example.com / DemoOrg!2026 | "
                "attendee.demo@example.com / DemoUser!2026"
            )
        )
