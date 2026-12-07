from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Clinic, Owner, Pet, PetOwnership, Profile, Visit
from .tests_frontend_records import API, account


class FinalRecordFixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.now = timezone.now().replace(microsecond=0)
        cls.clinic_a = Clinic.objects.create(name="Fictional Clinic A")
        cls.clinic_b = Clinic.objects.create(name="Fictional Clinic B")
        cls.provider_a = account("fixture-a", Profile.Role.VETERINARIAN, clinic=cls.clinic_a)
        cls.teammate = account("fixture-teammate", Profile.Role.CLINIC_STAFF, clinic=cls.clinic_a)
        cls.provider_b = account("fixture-b", Profile.Role.VETERINARIAN, clinic=cls.clinic_b)
        cls.owner_a, cls.pet_a = cls.patient(cls.clinic_a, "Marigold", "Alder", "A123456789")
        _, cls.pet_a2 = cls.patient(cls.clinic_a, "Clover", "Briar", "A987654321")
        _, cls.pet_b = cls.patient(cls.clinic_b, "Marigold", "Cedar", "B123456789")

    @staticmethod
    def patient(clinic, name, last_name, microchip):
        owner = Owner.objects.create(clinic=clinic, first_name="Fictional", last_name=last_name)
        pet = Pet.objects.create(
            clinic=clinic, name=name, species=Pet.Species.DOG, microchip_status=Pet.Microchip.YES,
            microchip_id=microchip,
        )
        PetOwnership.objects.create(pet=pet, owner=owner, is_primary=True)
        return owner, pet

    def write(self, method, path, payload):
        return getattr(self.client, method)(API + path, payload, content_type="application/json")

    def get_data(self, path):
        response = self.client.get(API + path)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def visit_payload(self, pet, **fields):
        return {
            "pet_id": pet.pk, "reason": "Fictional checkup", "status": Visit.Status.SCHEDULED,
            "occurred_at": (self.now + timedelta(days=2)).isoformat(), **fields,
        }

    def create_visit(self, pet, **fields):
        response = self.write("post", "visits/", self.visit_payload(pet, **fields))
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()


class FinalRecordRegressionTests(FinalRecordFixture):
    def test_reproductive_status_validates_create_and_edit_and_preserves_history(self):
        self.client.force_login(self.provider_a)
        path = f"pets/{self.pet_a.pk}/"
        pet_fields = {"owner_id": self.owner_a.pk, "name": "Fictional Finch", "species": "dog"}
        for fields in (
            {"sex": "male", "reproductive_status": "spayed"},
            {"sex": "female", "reproductive_status": "neutered"},
            {"sex": "unknown", "reproductive_status": "spayed"},
            {"reproductive_status": "neutered"},
        ):
            with self.subTest(fields=fields):
                invalid = self.write("post", "pets/", {**pet_fields, **fields})
                self.assertEqual(invalid.status_code, 400, invalid.content)
                self.assertEqual(set(invalid.json()["errors"]), {"reproductive_status"})
        self.assertFalse(Pet.objects.filter(name=pet_fields["name"]).exists())

        male = self.write("patch", path, {"sex": "male", "reproductive_status": "neutered"})
        self.assertEqual(male.status_code, 200, male.content)
        invalid_edit = self.write("patch", path, {"sex": "female"})
        self.assertEqual(invalid_edit.status_code, 400, invalid_edit.content)
        self.assertEqual(set(invalid_edit.json()["errors"]), {"reproductive_status"})
        self.assertEqual(self.get_data(path)["reproductive_status"], "neutered")
        female = self.write("patch", path, {"sex": "female", "reproductive_status": "spayed"})
        self.assertEqual(female.status_code, 200, female.content)
        self.assertEqual(self.get_data(path)["reproductive_status_label"], "Spayed")
        for status in ("intact", "unknown"):
            with self.subTest(status=status):
                edited = self.write("patch", path, {"sex": "unknown", "reproductive_status": status})
                self.assertEqual(edited.status_code, 200, edited.content)
                self.assertEqual(self.get_data(path)["reproductive_status"], status)

        Pet.objects.filter(pk=self.pet_a2.pk).update(sex="female", reproductive_status="neutered")
        old_path = f"pets/{self.pet_a2.pk}/"
        old_edit = self.write("patch", old_path, {"notes": "Fictional historical note"})
        self.assertEqual(old_edit.status_code, 200, old_edit.content)
        self.assertEqual(self.get_data(old_path)["reproductive_status"], "neutered")

    def test_visit_picker_options_are_scoped_and_include_patient_and_owner_identifiers(self):
        self.client.force_login(self.provider_a)
        options = self.get_data("options/")
        self.assertEqual(options["visit_assignment"], {
            "clinic_id": self.clinic_a.pk, "clinic_name": self.clinic_a.name,
            "clinician_id": self.provider_a.pk, "clinician_name": self.provider_a.username,
        })
        picks = {pet["id"]: pet for pet in options["pets"]}
        # Vets look up every clinic, so another clinic's patient can be picked too (the visit stays in clinic A).
        self.assertEqual(set(picks), {self.pet_a.pk, self.pet_a2.pk, self.pet_b.pk})
        selected = picks[self.pet_a.pk]
        self.assertEqual(selected["owner_id"], self.owner_a.pk)
        self.assertEqual(selected["owner_name"], "Fictional Alder")
        self.assertEqual(selected["microchip_id"], self.pet_a.microchip_id)

        self.pet_a2.archived_at = self.now
        self.pet_a2.save(update_fields=["archived_at"])
        self.assertEqual([pet["id"] for pet in self.get_data("options/")["pets"]], [self.pet_a.pk, self.pet_b.pk])
        for pet_id in ("Marigold", self.pet_a2.pk):
            with self.subTest(pet_id=pet_id):
                refused = self.write("post", "visits/", self.visit_payload(self.pet_a, pet_id=pet_id))
                self.assertEqual(refused.status_code, 400, refused.content)
                self.assertEqual(set(refused.json()["errors"]), {"pet_id"})
        self.assertFalse(Visit.objects.exists())

    def test_visit_creation_requires_an_approved_active_clinic_and_clinical_reason(self):
        pending = account("fixture-pending", Profile.Role.VETERINARIAN, clinic=self.clinic_a, approved=False)
        unassigned = account("fixture-unassigned", Profile.Role.VETERINARIAN)
        for user in (pending, unassigned):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                denied = self.write("post", "visits/", self.visit_payload(self.pet_a))
                self.assertEqual(denied.status_code, 403, denied.content)

        self.client.force_login(self.provider_a)
        incomplete = self.visit_payload(self.pet_a)
        del incomplete["reason"]
        denied = self.write("post", "visits/", incomplete)
        self.assertEqual(denied.status_code, 400, denied.content)
        self.assertEqual(set(denied.json()["errors"]), {"presenting_concern"})
        self.clinic_a.archived_at = self.now
        self.clinic_a.save(update_fields=["archived_at"])
        denied = self.write("post", "visits/", self.visit_payload(self.pet_a))
        self.assertEqual(denied.status_code, 403, denied.content)
        self.assertFalse(Visit.objects.exists())

    def test_visit_management_uses_visit_clinic_and_preserves_author_on_teammate_edit(self):
        self.client.force_login(self.provider_a)
        local = self.create_visit(self.pet_a)
        outside = Visit.objects.create(
            pet=self.pet_a, clinic=self.clinic_b, clinician=self.provider_b,
            occurred_at=self.now + timedelta(days=2), reason="Other clinic fixture",
        )
        # Front desk looks up every clinic's visits, sees its own clinic's upcoming visits, and changes none.
        self.client.force_login(self.teammate)
        self.assertEqual({visit["id"] for visit in self.get_data("visits/")}, {local["id"], outside.pk})
        self.assertEqual([visit["id"] for visit in self.get_data("dashboard/")["upcoming_visits"]], [local["id"]])
        outside_path = f"visits/{outside.pk}/"
        local_path = f"visits/{local['id']}/"
        self.assertEqual(self.client.get(API + outside_path).status_code, 200)
        for path in (outside_path, local_path):
            with self.subTest(front_desk=path):
                self.assertEqual(self.write("patch", path, {"notes": "Front desk fixture"}).status_code, 403)
                self.assertEqual(self.write("delete", path, {}).status_code, 403)
        # A vet can read another clinic's visit but not change or archive it.
        self.client.force_login(self.provider_a)
        self.assertFalse(self.get_data(outside_path)["permissions"]["update"])
        self.assertEqual(self.write("patch", outside_path, {"notes": "Outside clinic fixture"}).status_code, 403)
        self.assertEqual(self.write("delete", outside_path, {}).status_code, 403)
        outside.refresh_from_db()
        self.assertEqual(outside.notes, "")
        self.assertIsNone(outside.archived_at)

        # A second vet at the same clinic edits the visit; the author stays the first vet.
        colleague = account("fixture-a-colleague", Profile.Role.VETERINARIAN, clinic=self.clinic_a)
        self.client.force_login(colleague)
        refused = self.write("patch", local_path, {"clinician_id": colleague.pk})
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(set(refused.json()["errors"]), {"clinician_id"})
        edit = self.write("patch", local_path, {"notes": "Fictional teammate update"})
        self.assertEqual(edit.status_code, 200, edit.content)
        self.assertEqual(edit.json()["author"], self.provider_a.username)
        self.assertEqual(edit.json()["clinician_id"], self.provider_a.pk)
        visit = Visit.objects.get(pk=local["id"])
        self.assertEqual(visit.created_by_id, self.provider_a.pk)
        self.assertEqual(visit.updated_by_id, colleague.pk)

    def test_dashboard_counts_distinct_recent_clinic_patients_and_reacts_to_status_changes(self):
        self.client.force_login(self.provider_b)
        self.create_visit(self.pet_b, status="completed", occurred_at=self.now.isoformat())
        self.client.force_login(self.provider_a)
        initial = self.get_data("dashboard/")
        self.assertEqual(initial["recent_record_count"], 2)
        self.assertEqual(initial["recent_records"], [])
        past = self.now - timedelta(days=31)
        Pet.objects.filter(clinic=self.clinic_a).update(created_at=past, updated_at=past)
        self.assertEqual(self.get_data("dashboard/")["recent_record_count"], 0)
        future = self.create_visit(self.pet_a)
        scheduled = self.get_data("dashboard/")
        self.assertEqual(scheduled["recent_record_count"], 1)
        self.assertEqual([record["record_id"] for record in scheduled["recent_records"]], [future["id"]])

        self.create_visit(self.pet_a, status="completed", occurred_at=self.now.isoformat())
        dashboard = self.get_data("dashboard/")
        self.assertEqual(dashboard["recent_record_count"], 1)
        self.assertEqual(dashboard["upcoming_visit_count"], 1)
        cancelled = self.write("patch", f"visits/{future['id']}/", {"status": "cancelled"})
        self.assertEqual(cancelled.status_code, 200, cancelled.content)
        after = self.get_data("dashboard/")
        self.assertEqual(after["upcoming_visit_count"], 0)
        self.assertEqual(after["upcoming_visits"], [])
        self.assertEqual(after["recent_record_count"], 1)
        self.assertEqual([record["record_id"] for record in after["recent_records"]], [future["id"]])

    def test_recent_activity_respects_reassigned_clinic_access_and_session_switch(self):
        self.client.force_login(self.provider_a)
        visit = self.create_visit(self.pet_a, status="completed", occurred_at=self.now.isoformat())
        own = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([row["record_id"] for row in own], [visit["id"]])
        self.assertEqual(self.write("post", "logout/", {}).status_code, 200)
        self.assertEqual(self.client.get(API + "dashboard/").status_code, 401)
        colleague = account("fixture-a-colleague", Profile.Role.VETERINARIAN, clinic=self.clinic_a)
        self.client.force_login(colleague)
        self.assertEqual(self.get_data("dashboard/")["recent_records"], [])
        edited = self.write("patch", f"visits/{visit['id']}/", {"notes": "Fictional teammate note"})
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertEqual([row["record_id"] for row in self.get_data("dashboard/")["recent_records"]], [visit["id"]])
        self.client.force_login(self.provider_a)
        creator_activity = self.get_data("dashboard/")["recent_records"][0]
        self.assertEqual(creator_activity["record_id"], visit["id"])
        self.assertEqual(parse_datetime(creator_activity["last_record_at"]), Visit.objects.get(pk=visit["id"]).created_at)

        Profile.objects.filter(user=self.provider_a).update(clinic=self.clinic_b)
        self.client.force_login(self.provider_a)
        self.assertEqual(self.get_data("dashboard/")["recent_records"], [])

    def test_admin_can_choose_visit_clinic_and_front_desk_cannot_create_visits(self):
        self.client.force_login(self.teammate)
        self.assertFalse(self.get_data("options/")["clinicians"])
        for fields in ({}, {"clinician_id": self.provider_a.pk}):
            with self.subTest(fields=fields):
                refused = self.write("post", "visits/", self.visit_payload(self.pet_a, **fields))
                self.assertEqual(refused.status_code, 403, refused.content)
        self.assertFalse(Visit.objects.exists())

        admin = account("fixture-admin", Profile.Role.ADMIN)
        self.client.force_login(admin)
        refused = self.write("post", "visits/", self.visit_payload(
            self.pet_b, clinic_id=self.clinic_b.pk, clinician_id=self.provider_a.pk))
        self.assertEqual(set(refused.json()["errors"]), {"clinician_id"})
        admin_visit = self.create_visit(self.pet_b, clinic_id=self.clinic_b.pk, clinician_id=self.provider_b.pk)
        self.assertEqual(admin_visit["clinic_id"], self.clinic_b.pk)
        self.assertEqual(admin_visit["clinician_id"], self.provider_b.pk)

        Clinic.objects.filter(pk=self.clinic_a.pk).update(archived_at=self.now)
        self.assertEqual(self.get_data("options/")["visit_assignment"]["clinic_id"], self.clinic_b.pk)
        Clinic.objects.filter(pk=self.clinic_b.pk).update(archived_at=self.now)
        self.assertIsNone(self.get_data("options/")["visit_assignment"])
        denied = self.write("post", "visits/", self.visit_payload(self.pet_b))
        self.assertEqual(denied.status_code, 403, denied.content)
        self.assertEqual(Visit.objects.count(), 1)
