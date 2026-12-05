from django.test import TestCase

from .models import Clinic, Owner, Profile
from .tests_frontend_records import API, account


class PhoneRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.clinic = Clinic.objects.create(name="Fictional Phone Clinic")
        cls.provider = account("phone-provider", Profile.Role.VETERINARIAN, clinic=cls.clinic)
        cls.admin = account("phone-admin", Profile.Role.ADMIN)

    def write(self, method, path, payload):
        return getattr(self.client, method)(API + path, payload, content_type="application/json")

    def test_mr11_equivalent_formats_keep_canonical_owner_phones(self):
        self.client.force_login(self.provider)
        source = self.write("post", "owners/", {
            "first_name": "Fictional", "last_name": "Caller",
            "phone": "2695550100", "emergency_contact_phone": "+442079460958",
        })
        self.assertEqual(source.status_code, 201, source.content)
        path = f"owners/{source.json()['id']}/"
        follow_up = self.write("patch", path, {
            "phone": "+1 (269) 555-0100", "emergency_contact_phone": "+44 (20) 7946-0958",
        })
        self.assertEqual(follow_up.status_code, 200, follow_up.content)
        detail = self.client.get(API + path)
        self.assertEqual(detail.status_code, 200, detail.content)
        owner = Owner.objects.get(pk=source.json()["id"])
        for field, expected in {"phone": "+12695550100", "emergency_contact_phone": "+442079460958"}.items():
            for response in (source, follow_up, detail):
                self.assertEqual(response.json()[field], expected)
            self.assertEqual(getattr(owner, field), expected)

    def test_invalid_phone_values_leave_saved_record_intact(self):
        self.client.force_login(self.provider)
        owner = Owner.objects.create(
            clinic=self.clinic, first_name="Fictional", last_name="Caller", phone="+12695550100",
        )
        for field, value in [
            ("phone", "26955501009"), ("phone", "0695550100"), ("phone", "+1 (069) 555-0100"),
            ("phone", "2695550100x"),
            ("phone", "2695550100 ext 2"), ("emergency_contact_phone", "+4420"),
            ("emergency_contact_phone", "+0123456789"), ("emergency_contact_phone", "+4420794609581234"),
        ]:
            with self.subTest(field=field, value=value):
                result = self.write("patch", f"owners/{owner.pk}/", {field: value})
                self.assertEqual(result.status_code, 400, result.content)
                self.assertEqual(set(result.json()["errors"]), {field})
                owner.refresh_from_db()
                self.assertEqual(owner.phone, "+12695550100")
                self.assertEqual(owner.emergency_contact_phone, "")

    def test_clinic_phone_accepts_international_and_can_be_cleared(self):
        self.client.force_login(self.admin)
        result = self.write("post", "clinics/", {
            "name": "Fictional Overseas Clinic", "phone": "+39 02 123456",
        })
        self.assertEqual(result.status_code, 201, result.content)
        clinic = Clinic.objects.get(pk=result.json()["id"])
        path = f"clinics/{clinic.pk}/"
        self.assertEqual(clinic.phone, "+3902123456")
        self.assertEqual(self.client.get(API + path).json()["phone"], "+3902123456")
        bad_edit = self.write("patch", path, {"phone": "+39"})
        self.assertEqual(bad_edit.status_code, 400, bad_edit.content)
        self.assertEqual(set(bad_edit.json()["errors"]), {"phone"})
        cleared = self.write("patch", path, {"phone": None})
        self.assertEqual(cleared.status_code, 200, cleared.content)
        clinic.refresh_from_db()
        self.assertEqual(clinic.phone, "")
