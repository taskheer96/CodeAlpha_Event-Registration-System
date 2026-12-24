"""Automated tests for user registration, JWT auth, token refresh, and RBAC profile."""

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User


class AuthAPITests(APITestCase):
    """Test suite covering authentication, security, and profile endpoints."""

    def setUp(self):
        self.register_url = reverse("accounts:register")
        self.login_url = reverse("accounts:login")
        self.refresh_url = reverse("accounts:token-refresh")
        self.profile_url = reverse("accounts:profile")

        self.user_payload = {
            "username": "alice",
            "email": "alice@example.com",
            "first_name": "Alice",
            "last_name": "Smith",
            "password": "StrongPassword!123",
            "password_confirm": "StrongPassword!123",
        }

    def test_register_user_success(self):
        response = self.client.post(self.register_url, self.user_payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])
        data = response.data["data"]
        self.assertEqual(data["email"], "alice@example.com")
        self.assertEqual(data["role"], User.Role.USER)
        self.assertNotIn("password", data)

        user = User.objects.get(email="alice@example.com")
        self.assertTrue(user.check_password("StrongPassword!123"))
        self.assertNotEqual(user.password, "StrongPassword!123")

    def test_register_rejects_duplicate_email(self):
        User.objects.create_user(
            email="alice@example.com",
            username="alice_existing",
            password="StrongPassword!123",
        )
        response = self.client.post(self.register_url, self.user_payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])

    def test_register_rejects_mismatched_passwords(self):
        payload = {**self.user_payload, "password_confirm": "Different!123"}
        response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])

    def test_register_prevents_role_privilege_escalation(self):
        for role in (User.Role.ADMIN, User.Role.ORGANIZER):
            payload = {
                **self.user_payload,
                "username": f"escalate_{role.lower()}",
                "email": f"escalate_{role.lower()}@example.com",
                "role": role,
            }
            response = self.client.post(self.register_url, payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertFalse(User.objects.filter(email=payload["email"]).exists())

    def test_register_rejects_weak_password(self):
        payload = {**self.user_payload, "password": "123", "password_confirm": "123"}
        response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_returns_jwt_tokens_and_profile(self):
        User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword!123",
            first_name="Alice",
        )
        response = self.client.post(
            self.login_url,
            {"email": "ALICE@EXAMPLE.COM", "password": "StrongPassword!123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["email"], "alice@example.com")
        self.assertNotIn("password", response.data["user"])

    def test_login_rejects_invalid_credentials(self):
        User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword!123",
        )
        response = self.client.post(
            self.login_url,
            {"email": "alice@example.com", "password": "WrongPassword!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data["success"])

    def test_login_rejects_inactive_user(self):
        User.objects.create_user(
            email="inactive@example.com",
            username="inactive_user",
            password="StrongPassword!123",
            is_active=False,
        )
        response = self.client.post(
            self.login_url,
            {"email": "inactive@example.com", "password": "StrongPassword!123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "account_inactive")

    def test_token_refresh_rotates_and_blacklists_old_token(self):
        User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword!123",
        )
        login_res = self.client.post(
            self.login_url,
            {"email": "alice@example.com", "password": "StrongPassword!123"},
            format="json",
        )
        old_refresh = login_res.data["refresh"]

        refresh_res = self.client.post(
            self.refresh_url,
            {"refresh": old_refresh},
            format="json",
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        self.assertIn("access", refresh_res.data)
        self.assertIn("refresh", refresh_res.data)
        self.assertNotEqual(refresh_res.data["refresh"], old_refresh)

        # Re-using the rotated refresh token must fail
        reuse_res = self.client.post(
            self.refresh_url,
            {"refresh": old_refresh},
            format="json",
        )
        self.assertEqual(reuse_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_profile_requires_authentication(self):
        response = self.client.get(self.profile_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_profile_with_invalid_token_returns_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid.jwt.token")
        response = self.client.get(self.profile_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_profile_returns_authenticated_user(self):
        User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword!123",
        )
        login_res = self.client.post(
            self.login_url,
            {"email": "alice@example.com", "password": "StrongPassword!123"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")
        response = self.client.get(self.profile_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "alice@example.com")
        self.assertEqual(response.data["role"], User.Role.USER)
        self.assertNotIn("password", response.data)

    def test_register_and_login_reject_oversized_password(self):
        huge_password = "A" * 200
        reg_payload = {
            **self.user_payload,
            "password": huge_password,
            "password_confirm": huge_password,
        }
        reg_res = self.client.post(self.register_url, reg_payload, format="json")
        self.assertEqual(reg_res.status_code, status.HTTP_400_BAD_REQUEST)

        login_res = self.client.post(
            self.login_url,
            {"email": "alice@example.com", "password": huge_password},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_deactivated_user_existing_jwt_is_rejected(self):
        user = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword!123",
        )
        login_res = self.client.post(
            self.login_url,
            {"email": "alice@example.com", "password": "StrongPassword!123"},
            format="json",
        )
        access = login_res.data["access"]

        user.is_active = False
        user.save(update_fields=["is_active"])

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        profile_res = self.client.get(self.profile_url)
        self.assertEqual(profile_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_promote_action_blocks_non_admin_staff(self):
        from django.contrib import admin as django_admin
        from django.core.exceptions import PermissionDenied
        from django.test import RequestFactory

        staff_user = User.objects.create_user(
            email="staff@example.com",
            username="staff_only",
            password="StrongPassword!123",
            is_staff=True,
        )
        request = RequestFactory().post("/admin/accounts/user/")
        request.user = staff_user

        user_admin = django_admin.site._registry[User]
        with self.assertRaises(PermissionDenied):
            user_admin.promote_to_organizer(request, User.objects.filter(pk=staff_user.pk))

    def test_admin_autocomplete_scoped_for_non_admin_staff(self):
        from django.contrib.auth.models import Permission

        User.objects.create_user(
            email="secret_attendee@example.com",
            username="secret_att",
            password="StrongPassword!123",
        )
        staff_user = User.objects.create_user(
            email="staff_auto@example.com",
            username="staff_auto",
            password="StrongPassword!123",
            is_staff=True,
        )
        staff_user.user_permissions.add(
            Permission.objects.get(codename="view_event"),
            Permission.objects.get(codename="change_event"),
            Permission.objects.get(codename="view_user"),
        )
        self.client.force_login(staff_user)
        res = self.client.get(
            "/admin/autocomplete/?app_label=events&model_name=event&field_name=organizer&term=example.com"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertNotContains(res, "secret_attendee@example.com")
        self.assertContains(res, "staff_auto@example.com")
