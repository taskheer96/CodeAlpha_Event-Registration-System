"""Automated tests for event discovery, filtering, organizer management, and permissions."""

from datetime import timedelta
import uuid

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from events.models import Event
from registrations.models import Registration


class EventAPITests(APITestCase):
    """Test suite for event CRUD, filtering, searching, sorting, and RBAC."""

    def setUp(self):
        self.now = timezone.now()
        self.list_url = reverse("events:event-list")

        self.regular_user = User.objects.create_user(
            email="user@example.com",
            username="regular_user",
            password="StrongPassword!123",
        )
        self.organizer = User.objects.create_organizer(
            email="org1@example.com",
            username="organizer1",
            password="StrongPassword!123",
        )
        self.other_organizer = User.objects.create_organizer(
            email="org2@example.com",
            username="organizer2",
            password="StrongPassword!123",
        )
        self.admin_user = User.objects.create_superuser(
            email="admin@example.com",
            username="admin_user",
            password="StrongPassword!123",
        )

        self.published_event = Event.objects.create(
            title="Django Architecture Workshop",
            description="Hands-on backend workshop.",
            category="Technology",
            venue="Auditorium A",
            location="Bengaluru",
            start_datetime=self.now + timedelta(days=10),
            end_datetime=self.now + timedelta(days=10, hours=4),
            registration_deadline=self.now + timedelta(days=8),
            capacity=50,
            organizer=self.organizer,
            status=Event.Status.PUBLISHED,
        )
        self.second_event = Event.objects.create(
            title="Cloud Security Conference",
            description="Zero trust and API security.",
            category="Security",
            venue="Expo Center",
            location="Mumbai",
            start_datetime=self.now + timedelta(days=20),
            end_datetime=self.now + timedelta(days=20, hours=6),
            registration_deadline=self.now + timedelta(days=18),
            capacity=100,
            organizer=self.other_organizer,
            status=Event.Status.PUBLISHED,
        )
        self.draft_event = Event.objects.create(
            title="Unpublished Draft Meetup",
            description="Internal draft.",
            category="Technology",
            venue="Room 101",
            location="Delhi",
            start_datetime=self.now + timedelta(days=30),
            end_datetime=self.now + timedelta(days=30, hours=2),
            registration_deadline=self.now + timedelta(days=25),
            capacity=20,
            organizer=self.organizer,
            status=Event.Status.DRAFT,
        )

    def _valid_event_payload(self, **overrides):
        payload = {
            "title": "PostgreSQL Performance Day",
            "description": "Deep dive into indexing and locks.",
            "category": "Database",
            "venue": "Main Hall",
            "location": "Hyderabad",
            "start_datetime": (self.now + timedelta(days=15)).isoformat(),
            "end_datetime": (self.now + timedelta(days=15, hours=3)).isoformat(),
            "registration_deadline": (self.now + timedelta(days=12)).isoformat(),
            "capacity": 40,
            "status": Event.Status.PUBLISHED,
        }
        payload.update(overrides)
        return payload

    def test_public_list_shows_only_published_events(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [item["title"] for item in response.data["results"]]
        self.assertIn(self.published_event.title, titles)
        self.assertIn(self.second_event.title, titles)
        self.assertNotIn(self.draft_event.title, titles)

    def test_list_filtering_searching_and_sorting(self):
        # Filter by category
        res_cat = self.client.get(self.list_url, {"category": "technology"})
        self.assertEqual(res_cat.data["count"], 1)
        self.assertEqual(res_cat.data["results"][0]["title"], self.published_event.title)

        # Filter by location
        res_loc = self.client.get(self.list_url, {"location": "mum"})
        self.assertEqual(res_loc.data["count"], 1)
        self.assertEqual(res_loc.data["results"][0]["title"], self.second_event.title)

        # Filter by date
        target_date = self.published_event.start_datetime.date().isoformat()
        res_date = self.client.get(self.list_url, {"date": target_date})
        self.assertEqual(res_date.data["count"], 1)

        # Search by title
        res_search = self.client.get(self.list_url, {"search": "Security"})
        self.assertEqual(res_search.data["count"], 1)
        self.assertEqual(res_search.data["results"][0]["title"], self.second_event.title)

        # Sort descending by start_datetime
        res_sort = self.client.get(self.list_url, {"ordering": "-start_datetime"})
        self.assertEqual(res_sort.data["results"][0]["title"], self.second_event.title)

    def test_event_detail_includes_organizer_and_availability(self):
        url = reverse("events:event-detail", kwargs={"pk": self.published_event.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["available_seats"], 50)
        self.assertEqual(response.data["confirmed_registrations"], 0)
        self.assertEqual(response.data["organizer"]["username"], self.organizer.username)
        self.assertNotIn("password", response.data["organizer"])

    def test_invalid_event_id_returns_404(self):
        url = reverse("events:event-detail", kwargs={"pk": uuid.uuid4()})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_organizer_can_create_event(self):
        self.client.force_authenticate(user=self.organizer)
        response = self.client.post(self.list_url, self._valid_event_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["organizer"]["id"], str(self.organizer.id))
        self.assertEqual(response.data["available_seats"], 40)

    def test_regular_user_cannot_create_event(self):
        self.client.force_authenticate(user=self.regular_user)
        response = self.client.post(self.list_url, self._valid_event_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_user_cannot_create_event(self):
        response = self.client.post(self.list_url, self._valid_event_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_invalid_event_date_ranges_and_capacity_rejected(self):
        self.client.force_authenticate(user=self.organizer)

        # End before start
        bad_dates = self._valid_event_payload(
            end_datetime=(self.now + timedelta(days=14)).isoformat()
        )
        res1 = self.client.post(self.list_url, bad_dates, format="json")
        self.assertEqual(res1.status_code, status.HTTP_400_BAD_REQUEST)

        # Deadline after start
        bad_deadline = self._valid_event_payload(
            registration_deadline=(self.now + timedelta(days=16)).isoformat()
        )
        res2 = self.client.post(self.list_url, bad_deadline, format="json")
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

        # Negative capacity
        bad_capacity = self._valid_event_payload(capacity=-5)
        res3 = self.client.post(self.list_url, bad_capacity, format="json")
        self.assertEqual(res3.status_code, status.HTTP_400_BAD_REQUEST)

    def test_organizer_can_update_own_event_but_not_others(self):
        own_url = reverse("events:event-detail", kwargs={"pk": self.published_event.pk})
        other_url = reverse("events:event-detail", kwargs={"pk": self.second_event.pk})

        self.client.force_authenticate(user=self.organizer)
        ok_res = self.client.patch(own_url, {"title": "Updated Workshop Title"}, format="json")
        self.assertEqual(ok_res.status_code, status.HTTP_200_OK)
        self.assertEqual(ok_res.data["title"], "Updated Workshop Title")

        forbidden_res = self.client.patch(other_url, {"title": "Hijacked Title"}, format="json")
        self.assertEqual(forbidden_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_update_any_event(self):
        url = reverse("events:event-detail", kwargs={"pk": self.second_event.pk})
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.patch(url, {"location": "Pune"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["location"], "Pune")

    def test_delete_published_event_soft_cancels_to_preserve_history(self):
        Registration.objects.create(
            user=self.regular_user,
            event=self.published_event,
            status=Registration.Status.CONFIRMED,
        )
        url = reverse("events:event-detail", kwargs={"pk": self.published_event.pk})
        self.client.force_authenticate(user=self.organizer)
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.published_event.refresh_from_db()
        self.assertEqual(self.published_event.status, Event.Status.CANCELLED)
        self.assertEqual(Registration.objects.filter(event=self.published_event).count(), 1)

    def test_delete_empty_draft_event_removes_record(self):
        url = reverse("events:event-detail", kwargs={"pk": self.draft_event.pk})
        self.client.force_authenticate(user=self.organizer)
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Event.objects.filter(pk=self.draft_event.pk).exists())

    def test_cannot_reduce_capacity_below_confirmed_registrations(self):
        Registration.objects.create(
            user=self.regular_user,
            event=self.published_event,
            status=Registration.Status.CONFIRMED,
        )
        Registration.objects.create(
            user=self.admin_user,
            event=self.published_event,
            status=Registration.Status.CONFIRMED,
        )
        url = reverse("events:event-detail", kwargs={"pk": self.published_event.pk})
        self.client.force_authenticate(user=self.organizer)
        response = self.client.patch(url, {"capacity": 1}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_openapi_schema_and_docs_are_accessible(self):
        schema_res = self.client.get(reverse("schema"))
        self.assertEqual(schema_res.status_code, status.HTTP_200_OK)

        docs_res = self.client.get(reverse("swagger-ui"))
        self.assertEqual(docs_res.status_code, status.HTTP_200_OK)

        redoc_res = self.client.get(reverse("redoc"))
        self.assertEqual(redoc_res.status_code, status.HTTP_200_OK)
        self.assertContains(redoc_res, "redoc@2.5.4/bundles/redoc.standalone.js")
        self.assertNotContains(redoc_res, "redoc@latest")

    def test_delete_completed_event_returns_409(self):
        completed_event = Event.objects.create(
            title="Already Completed Conference",
            description="Past event.",
            category="Technology",
            venue="Hall C",
            location="Pune",
            start_datetime=self.now - timedelta(days=2),
            end_datetime=self.now - timedelta(days=1),
            registration_deadline=self.now - timedelta(days=3),
            capacity=30,
            organizer=self.organizer,
            status=Event.Status.COMPLETED,
        )
        url = reverse("events:event-detail", kwargs={"pk": completed_event.pk})
        self.client.force_authenticate(user=self.organizer)
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "event_completed")

    def test_home_portal_html_and_json_negotiation(self):
        html_res = self.client.get(reverse("home"), HTTP_ACCEPT="text/html")
        self.assertEqual(html_res.status_code, status.HTTP_200_OK)
        self.assertContains(html_res, "Event Registration System")
        self.assertContains(html_res, self.published_event.title)
        self.assertNotContains(html_res, self.draft_event.title)

        json_res = self.client.get(reverse("home"), HTTP_ACCEPT="application/json")
        self.assertEqual(json_res.status_code, status.HTTP_200_OK)
        self.assertEqual(json_res.json()["status"], "ok")
        self.assertIn("swagger_ui", json_res.json()["links"])

    def test_health_check_verifies_database(self):
        response = self.client.get(reverse("api-health"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["database"], "connected")

    def test_seed_demo_command_is_idempotent(self):
        from django.core.management import call_command
        from io import StringIO

        out = StringIO()
        call_command("seed_demo", stdout=out)
        initial_events = Event.objects.count()
        call_command("seed_demo", stdout=out)
        self.assertEqual(Event.objects.count(), initial_events)
        self.assertIn("Demo data ready", out.getvalue())

    def test_malformed_event_uuid_returns_404(self):
        res = self.client.get("/api/events/not-a-valid-uuid/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_oversized_event_description_rejected(self):
        self.client.force_authenticate(user=self.organizer)
        payload = self._valid_event_payload(description="x" * 10001)
        res = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_event_model_clean_blocks_capacity_below_confirmed(self):
        from django.core.exceptions import ValidationError

        Registration.objects.create(
            user=self.regular_user,
            event=self.published_event,
            status=Registration.Status.CONFIRMED,
        )
        Registration.objects.create(
            user=self.admin_user,
            event=self.published_event,
            status=Registration.Status.CONFIRMED,
        )
        self.published_event.capacity = 1
        with self.assertRaises(ValidationError):
            self.published_event.full_clean()

    def test_security_headers_and_cors_hardening(self):
        from django.conf import settings

        self.assertFalse(settings.CORS_ALLOW_ALL_ORIGINS)
        self.assertFalse(settings.CORS_ALLOW_CREDENTIALS)
        res = self.client.get(reverse("api-health"))
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "DENY")

    def test_admin_add_event_page_renders_without_error(self):
        self.client.force_login(self.admin_user)
        res = self.client.get("/admin/events/event/add/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertContains(res, "Add event")

    def test_event_status_transition_guards(self):
        # Completed event cannot be reopened to PUBLISHED
        completed = Event.objects.create(
            title="Finished Conference",
            description="Already finished.",
            category="Tech",
            venue="Hall Z",
            location="Delhi",
            start_datetime=self.now - timedelta(days=2),
            end_datetime=self.now - timedelta(days=1),
            registration_deadline=self.now - timedelta(days=3),
            capacity=20,
            organizer=self.organizer,
            status=Event.Status.COMPLETED,
        )
        self.client.force_authenticate(user=self.organizer)
        reopen_res = self.client.patch(
            reverse("events:event-detail", kwargs={"pk": completed.pk}),
            {"status": Event.Status.PUBLISHED},
            format="json",
        )
        self.assertEqual(reopen_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Published event with confirmed registrations cannot revert to DRAFT
        Registration.objects.create(
            user=self.regular_user,
            event=self.published_event,
            status=Registration.Status.CONFIRMED,
        )
        revert_res = self.client.patch(
            reverse("events:event-detail", kwargs={"pk": self.published_event.pk}),
            {"status": Event.Status.DRAFT},
            format="json",
        )
        self.assertEqual(revert_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delete_already_cancelled_event_returns_clear_message(self):
        self.published_event.status = Event.Status.CANCELLED
        self.published_event.save(update_fields=["status"])
        self.client.force_authenticate(user=self.organizer)
        res = self.client.delete(
            reverse("events:event-detail", kwargs={"pk": self.published_event.pk})
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["message"], "This event is already cancelled.")
