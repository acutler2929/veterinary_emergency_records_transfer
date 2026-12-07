import json
from datetime import timedelta

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Clinic, Profile


SESSION = "/api/frontend/session/"
REGISTER = "/api/frontend/register/"
LOGIN = "/api/frontend/login/"
PASSWORD = "shoreline-fluent-city-915!"


class ProviderRegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = Client(enforce_csrf_checks=True)
        self.data = {
            "name": "  Taylor  Foreman ",
            "email": "Taylor.Foreman@EXAMPLE.TEST",
            "clinic_id": "  Maple Clinic  ",
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        }

    def post_json(self, url, data, *, csrf=True):
        token = self.client.get(SESSION).json()["csrf_token"] if csrf else ""
        return self.client.post(
            url, json.dumps(data), content_type="application/json", HTTP_X_CSRFTOKEN=token,
        )

    def test_register_saves_a_pending_account_that_can_sign_in_with_email(self):
        response = self.post_json(REGISTER, self.data)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(set(response.json()), {"confirmed", "status", "message"})
        self.assertTrue(response.json()["confirmed"])
        self.assertEqual(response.json()["status"], "pending")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIsNone(self.client.get(SESSION).json()["user"])
        self.assertFalse(Clinic.objects.exists())

        user = get_user_model().objects.get(email="taylor.foreman@example.test")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)
        self.assertEqual(user.get_full_name(), "Taylor Foreman")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.profile.requested_clinic, "Maple Clinic")
        self.assertEqual(user.profile.role, "")
        self.assertIsNone(user.profile.clinic_id)
        self.assertIsNone(user.profile.approved_at)
        self.assertIsNone(user.profile.approved_by_id)
        address = EmailAddress.objects.get(user=user)
        self.assertEqual(address.email, user.email)
        self.assertTrue(address.primary)
        self.assertFalse(address.verified)

        login = self.post_json(LOGIN, {"login": user.email.upper(), "password": PASSWORD})
        self.assertEqual(login.status_code, 200, login.content)
        payload = login.json()
        self.assertEqual(payload["user"]["id"], user.pk)
        self.assertIsNone(payload["role"])
        self.assertEqual(payload["enrollment_status"], "pending")
        self.assertEqual(payload["permissions"], {})
        self.assertEqual(payload["login_label"], "Username, email or phone")
        self.assertEqual(self.client.get("/api/frontend/dashboard/").status_code, 403)
        self.assertEqual(self.client.get("/api/frontend/options/").status_code, 403)
        admin = self.client.get(reverse("admin:auth_user_change", args=[user.pk]))
        self.assertEqual(admin.status_code, 302)
        self.assertIn("/admin/login/", admin["Location"])

    def test_duplicate_response_does_not_reveal_or_update_existing_account(self):
        clinic = Clinic.objects.create(name="Verified Clinic")
        existing = get_user_model().objects.create_user(
            username="existing", email=self.data["email"].lower(), password="Existing-password-42!",
        )
        Profile.objects.filter(user=existing).update(
            clinic=clinic, role=Profile.Role.CLINIC_STAFF, approved_at=timezone.now(),
        )
        submitted = self.post_json(REGISTER, self.data)
        new_request = self.post_json(REGISTER, {**self.data, "email": "new@example.test"})

        self.assertEqual(submitted.status_code, 202)
        self.assertEqual(new_request.status_code, 202)
        self.assertEqual(submitted.json(), new_request.json())
        existing.refresh_from_db()
        self.assertTrue(existing.check_password("Existing-password-42!"))
        self.assertEqual(existing.profile.requested_clinic, "")
        self.assertEqual(existing.profile.role, Profile.Role.CLINIC_STAFF)
        self.assertIsNotNone(existing.profile.approved_at)

    def test_rejects_invalid_fields_and_password_mismatch(self):
        response = self.post_json(
            REGISTER,
            {**self.data, "email": "invalid", "clinic_id": "  ", "password": "password",
             "confirm_password": "different"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()["errors"]), {"email", "clinic_id", "password", "confirm_password"})
        self.assertFalse(get_user_model().objects.exists())

    def test_rejects_client_supplied_roles_and_requires_csrf(self):
        self.assertEqual(self.post_json(REGISTER, self.data, csrf=False).status_code, 403)
        self.assertEqual(self.client.get(REGISTER).status_code, 405)

        response = self.post_json(
            REGISTER, {**self.data, "role": "admin", "is_superuser": True, "approved_at": "2026-10-15"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(get_user_model().objects.exists())

    @override_settings(ACCOUNT_RATE_LIMITS={"signup": "1/m/ip"})
    def test_signups_share_allauth_rate_limiting(self):
        self.assertEqual(self.post_json(REGISTER, self.data).status_code, 202)
        second = self.post_json(REGISTER, {**self.data, "email": "another@example.test"})
        self.assertEqual(second.status_code, 429)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_superuser_assigns_verified_clinic_and_approves_pending_request(self):
        self.assertEqual(self.post_json(REGISTER, self.data).status_code, 202)
        applicant = get_user_model().objects.get(email=self.data["email"].lower())
        administrator = get_user_model().objects.create_superuser(username="enrollment-admin")
        approved_clinic = Clinic.objects.create(name="Verified Clinic")
        archived_clinic = Clinic.objects.create(name="Archived Clinic", archived_at=timezone.now())
        other_clinic = Clinic.objects.create(name="Other Clinic")
        admin_client = Client()
        admin_client.force_login(administrator)
        url = reverse("admin:auth_user_change", args=[applicant.pk])
        approved_at = timezone.localtime() - timedelta(minutes=1)
        date_joined = timezone.localtime(applicant.date_joined)
        fields = {
            "username": applicant.username,
            "email": applicant.email,
            "first_name": applicant.first_name,
            "last_name": applicant.last_name,
            "is_active": "on",
            "date_joined_0": date_joined.strftime("%Y-%m-%d"),
            "date_joined_1": date_joined.strftime("%H:%M:%S"),
            "profile-TOTAL_FORMS": "1",
            "profile-INITIAL_FORMS": "1",
            "profile-MIN_NUM_FORMS": "0",
            "profile-MAX_NUM_FORMS": "1",
            "profile-0-id": applicant.profile.pk,
            "profile-0-user": applicant.pk,
            "profile-0-role": Profile.Role.VETERINARIAN,
            "profile-0-clinic": approved_clinic.pk,
            "profile-0-approved_at_0": approved_at.strftime("%Y-%m-%d"),
            "profile-0-approved_at_1": approved_at.strftime("%H:%M:%S"),
        }

        unauthorized_role = admin_client.post(url, {**fields, "profile-0-role": Profile.Role.ADMIN})
        self.assertContains(unauthorized_role, "Choose a provider role to approve this registration.")
        unavailable_clinic = admin_client.post(url, {**fields, "profile-0-clinic": archived_clinic.pk})
        self.assertContains(unavailable_clinic, "Assign an active clinic after verifying the requested affiliation.")
        self.assertIsNone(Profile.objects.get(user=applicant).approved_at)

        result = admin_client.post(url, fields)
        self.assertEqual(
            result.status_code, 302,
            result.context["errors"] if result.context else None,
        )
        updated = Profile.objects.get(user=applicant)
        self.assertEqual(updated.approved_by_id, administrator.pk)
        self.assertEqual(updated.clinic_id, approved_clinic.pk)
        self.assertEqual(updated.requested_clinic, "Maple Clinic")
        self.assertIsNotNone(updated.approved_at)

        payload = self.post_json(LOGIN, {"login": applicant.email, "password": PASSWORD}).json()
        self.assertEqual(payload["role"], Profile.Role.VETERINARIAN)
        self.assertIsNone(payload["enrollment_status"])
        self.assertTrue(payload["permissions"]["pets_create"])
        self.assertEqual(self.client.get(f"/api/frontend/clinics/{approved_clinic.pk}/").status_code, 200)
        # Approved staff look up every clinic, read-only.
        other = self.client.get(f"/api/frontend/clinics/{other_clinic.pk}/")
        self.assertEqual(other.status_code, 200)
        self.assertFalse(other.json()["permissions"]["update"])
