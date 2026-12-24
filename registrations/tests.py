"""Automated tests for event registration, cancellation, history, and concurrency."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
import uuid

from django.db import connections
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from events.models import Event
from registrations.models import Registration


class RegistrationAPITests(APITestCase):
    """Test suite covering registration lifecycle, edge cases, and authorization."""

    def setUp(self):
        self.now = timezone.now()
        self.organizer = User.objects.create_organizer(
            email="org@example.com",
            username="org_user",
            password="StrongPassword!123",
        )
        self.user1 = User.objects.create_user(
            email="user1@example.com",
            username="user1",
            password="StrongPassword!123",
        )
        self.user2 = User.objects.create_user(
            email="user2@example.com",
            username="user2",
            password="StrongPassword!123",
        )
        self.admin = User.objects.create_superuser(
            email="admin@example.com",
            username="admin_user",
            password="StrongPassword!123",
        )
        self.event = Event.objects.create(
            title="REST API Masterclass",
            description="Practical DRF workshop.",
            category="Technology",
            venue="Room 202",
            location="Chennai",
            start_datetime=self.now + timedelta(days=10),
            end_datetime=self.now + timedelta(days=10, hours=3),
            registration_deadline=self.now + timedelta(days=7),
            capacity=2,
            organizer=self.organizer,
            status=Event.Status.PUBLISHED,
        )

    def _register_url(self, event_id):
        return reverse("events:event-register", kwargs={"pk": event_id})

    def test_successful_registration_decrements_available_seats(self):
        self.client.force_authenticate(user=self.user1)
        response = self.client.post(self._register_url(self.event.pk))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["status"], Registration.Status.CONFIRMED)
        self.assertEqual(response.data["data"]["event"]["available_seats"], 1)

    def test_unauthenticated_registration_returns_401(self):
        response = self.client.post(self._register_url(self.event.pk))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_duplicate_active_registration_returns_409(self):
        self.client.force_authenticate(user=self.user1)
        first = self.client.post(self._register_url(self.event.pk))
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        second = self.client.post(self._register_url(self.event.pk))
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(second.data["error"]["code"], "duplicate_registration")

    def test_full_event_rejects_new_registration_with_409(self):
        user3 = User.objects.create_user(
            email="user3@example.com",
            username="user3",
            password="StrongPassword!123",
        )
        self.client.force_authenticate(user=self.user1)
        self.assertEqual(
            self.client.post(self._register_url(self.event.pk)).status_code,
            status.HTTP_201_CREATED,
        )
        self.client.force_authenticate(user=self.user2)
        self.assertEqual(
            self.client.post(self._register_url(self.event.pk)).status_code,
            status.HTTP_201_CREATED,
        )
        self.client.force_authenticate(user=user3)
        full_res = self.client.post(self._register_url(self.event.pk))
        self.assertEqual(full_res.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(full_res.data["error"]["code"], "event_full")

    def test_expired_deadline_rejected(self):
        expired_event = Event.objects.create(
            title="Past Deadline Event",
            description="Too late to register.",
            category="Business",
            venue="Hall B",
            location="Kolkata",
            start_datetime=self.now + timedelta(days=2),
            end_datetime=self.now + timedelta(days=2, hours=2),
            registration_deadline=self.now - timedelta(hours=1),
            capacity=10,
            organizer=self.organizer,
            status=Event.Status.PUBLISHED,
        )
        self.client.force_authenticate(user=self.user1)
        response = self.client.post(self._register_url(expired_event.pk))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "registration_deadline_passed")

    def test_cancelled_and_draft_events_reject_registration(self):
        self.client.force_authenticate(user=self.user1)
        for bad_status in (Event.Status.CANCELLED, Event.Status.DRAFT, Event.Status.COMPLETED):
            ev = Event.objects.create(
                title=f"Event {bad_status}",
                description="Not open.",
                category="Tech",
                venue="Room",
                location="City",
                start_datetime=self.now + timedelta(days=5),
                end_datetime=self.now + timedelta(days=5, hours=2),
                registration_deadline=self.now + timedelta(days=4),
                capacity=10,
                organizer=self.organizer,
                status=bad_status,
            )
            res = self.client.post(self._register_url(ev.pk))
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_event_id_returns_404(self):
        self.client.force_authenticate(user=self.user1)
        res = self.client.post(self._register_url(uuid.uuid4()))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_cancel_registration_releases_seat_and_preserves_history(self):
        self.client.force_authenticate(user=self.user1)
        reg_res = self.client.post(self._register_url(self.event.pk))
        reg_id = reg_res.data["data"]["id"]

        cancel_url = reverse("registrations:registration-cancel", kwargs={"pk": reg_id})
        cancel_res = self.client.delete(cancel_url)
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_res.data["data"]["status"], Registration.Status.CANCELLED)
        self.assertEqual(cancel_res.data["data"]["event"]["available_seats"], 2)

        # Record still exists in DB for history
        self.assertTrue(Registration.objects.filter(pk=reg_id).exists())

        # Double cancellation returns 409
        repeat_res = self.client.delete(cancel_url)
        self.assertEqual(repeat_res.status_code, status.HTTP_409_CONFLICT)

    def test_re_registration_after_cancellation_preserves_history(self):
        self.client.force_authenticate(user=self.user1)
        first = self.client.post(self._register_url(self.event.pk))
        first_id = first.data["data"]["id"]

        self.client.delete(reverse("registrations:registration-cancel", kwargs={"pk": first_id}))

        second = self.client.post(self._register_url(self.event.pk))
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        second_id = second.data["data"]["id"]
        self.assertNotEqual(first_id, second_id)

        user_regs = Registration.objects.filter(user=self.user1, event=self.event)
        self.assertEqual(user_regs.count(), 2)
        self.assertEqual(user_regs.filter(status=Registration.Status.CANCELLED).count(), 1)
        self.assertEqual(user_regs.filter(status=Registration.Status.CONFIRMED).count(), 1)

    def test_my_registrations_listing_and_status_filter(self):
        self.client.force_authenticate(user=self.user1)
        r1 = self.client.post(self._register_url(self.event.pk))
        self.client.delete(
            reverse("registrations:registration-cancel", kwargs={"pk": r1.data["data"]["id"]})
        )
        self.client.post(self._register_url(self.event.pk))

        my_url = reverse("registrations:my-registrations")
        all_res = self.client.get(my_url)
        self.assertEqual(all_res.status_code, status.HTTP_200_OK)
        self.assertEqual(all_res.data["count"], 2)

        confirmed_res = self.client.get(my_url, {"status": "CONFIRMED"})
        self.assertEqual(confirmed_res.data["count"], 1)

        cancelled_res = self.client.get(my_url, {"status": "CANCELLED"})
        self.assertEqual(cancelled_res.data["count"], 1)

    def test_user_cannot_access_or_cancel_another_users_registration(self):
        self.client.force_authenticate(user=self.user1)
        reg_id = self.client.post(self._register_url(self.event.pk)).data["data"]["id"]

        self.client.force_authenticate(user=self.user2)
        detail_url = reverse("registrations:registration-detail", kwargs={"pk": reg_id})
        cancel_url = reverse("registrations:registration-cancel", kwargs={"pk": reg_id})
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.delete(cancel_url).status_code, status.HTTP_403_FORBIDDEN)

        # Admin can view registration details
        self.client.force_authenticate(user=self.admin)
        admin_res = self.client.get(detail_url)
        self.assertEqual(admin_res.status_code, status.HTTP_200_OK)

    def test_registration_reports_is_event_cancelled(self):
        self.client.force_authenticate(user=self.user1)
        reg_res = self.client.post(self._register_url(self.event.pk))
        reg_id = reg_res.data["data"]["id"]
        self.assertFalse(reg_res.data["data"]["is_event_cancelled"])

        self.event.status = Event.Status.CANCELLED
        self.event.save(update_fields=["status"])

        detail_res = self.client.get(
            reverse("registrations:registration-detail", kwargs={"pk": reg_id})
        )
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_res.data["status"], Registration.Status.CONFIRMED)
        self.assertTrue(detail_res.data["is_event_cancelled"])


class ConcurrentRegistrationTests(TransactionTestCase):
    """Verify atomic locking prevents overbooking under simultaneous requests."""

    def setUp(self):
        now = timezone.now()
        self.organizer = User.objects.create_organizer(
            email="concurrent_org@example.com",
            username="concurrent_org",
            password="StrongPassword!123",
        )
        self.capacity = 3
        self.event = Event.objects.create(
            title="High Demand Concert",
            description="Limited capacity concurrency test.",
            category="Music",
            venue="Arena",
            location="Bengaluru",
            start_datetime=now + timedelta(days=10),
            end_datetime=now + timedelta(days=10, hours=3),
            registration_deadline=now + timedelta(days=8),
            capacity=self.capacity,
            organizer=self.organizer,
            status=Event.Status.PUBLISHED,
        )
        self.users = [
            User.objects.create_user(
                email=f"attendee{i}@example.com",
                username=f"attendee_{i}",
                password="StrongPassword!123",
            )
            for i in range(8)
        ]

    def test_concurrent_registrations_never_overbook(self):
        url = reverse("events:event-register", kwargs={"pk": self.event.pk})

        def attempt_register(user):
            client = APIClient()
            client.force_authenticate(user=user)
            try:
                response = client.post(url)
                return response.status_code
            finally:
                connections.close_all()

        status_codes = []
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(attempt_register, user) for user in self.users]
            for future in as_completed(futures):
                status_codes.append(future.result())

        created_count = status_codes.count(status.HTTP_201_CREATED)
        conflict_count = status_codes.count(status.HTTP_409_CONFLICT)

        self.assertEqual(created_count, self.capacity)
        self.assertEqual(conflict_count, len(self.users) - self.capacity)
        self.assertEqual(
            Registration.objects.filter(
                event=self.event, status=Registration.Status.CONFIRMED
            ).count(),
            self.capacity,
        )
