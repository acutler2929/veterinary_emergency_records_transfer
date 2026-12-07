import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from .models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Profile, Visit


PASSWORD = "Test-Records-42!"
API = "/api/frontend/"


def account(username, role="", *, clinic=None, approved=True):
    user = get_user_model().objects.create_user(username=username, password=PASSWORD)
    Profile.objects.filter(user=user).update(
        role=role, clinic=clinic, approved_at=timezone.now() if approved else None,
    )
    return user


class FrontendRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.clinic = Clinic.objects.create(name="First Clinic")
        cls.other_clinic = Clinic.objects.create(name="Other Clinic")
        cls.provider = account("vet", Profile.Role.VETERINARIAN, clinic=cls.clinic)
        cls.staff = account("staff", Profile.Role.CLINIC_STAFF, clinic=cls.clinic)
        cls.other_provider = account("other-vet", Profile.Role.VETERINARIAN, clinic=cls.other_clinic)
        cls.owner_account = account("owner", Profile.Role.PET_OWNER)
        cls.unapproved = account("unapproved", Profile.Role.VETERINARIAN, clinic=cls.clinic, approved=False)
        cls.admin = account("admin-records", Profile.Role.ADMIN)
        cls.other_owner = Owner.objects.create(clinic=cls.other_clinic, first_name="Other", last_name="Owner")
        cls.other_pet = Pet.objects.create(clinic=cls.other_clinic, name="Other Pet", species=Pet.Species.CAT)
        PetOwnership.objects.create(pet=cls.other_pet, owner=cls.other_owner, is_primary=True)

    def json_write(self, method, path, data=None, *, client=None, csrf=""):
        requester = client or self.client
        return getattr(requester, method)(
            API + path, json.dumps(data or {}), content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
        )

    def signed_in(self, user):
        client = Client(enforce_csrf_checks=True)
        token = client.get(API + "session/").json()["csrf_token"]
        login = self.json_write("post", "login/", {"login": user.username, "password": PASSWORD},
                                client=client, csrf=token)
        self.assertEqual(login.status_code, 200, login.content)
        return client, login.json()["csrf_token"]

    def create_owner(self, **kwargs):
        response = self.json_write("post", "owners/", {
            "first_name": "Pat", "last_name": "Taylor", "phone": "(269) 555-0100",
            "email": "PAT@Example.test", "emergency_contact_name": "Parker Taylor",
            "emergency_contact_phone": "+44 20 7946 0958", "address": "Local test address",
        }, **kwargs)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def create_pet(self, owner, **kwargs):
        response = self.json_write("post", "pets/", {
            "owner_id": str(owner["id"]), "name": "Pepper", "species": "dog", "adopted": True,
            "weight_lbs": "24.50", "age": "About 4 years", "sex": "female",
            "reproductive_status": "spayed", "microchip_id": "12345abcde",
            "critical": {
                "allergies": {"state": "recorded", "text": "Pollen\nDust"},
                "chronic_conditions": {"state": "unknown"},
                "procedures": {"state": "absent"},
            },
        }, **kwargs)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def test_upcoming_records_follow_dashboard_visits_and_active_ownerships(self):
        now = timezone.now()
        future = now + timedelta(days=1)
        owner = Owner.objects.create(clinic=self.clinic, first_name="Pat", last_name="Park")
        co_owner = Owner.objects.create(clinic=self.clinic, first_name="Sam", last_name="Park")
        former_owner = Owner.objects.create(clinic=self.clinic, first_name="Alex", last_name="Park")
        pepper = Pet.objects.create(clinic=self.clinic, name="Pepper", species=Pet.Species.DOG)
        scout = Pet.objects.create(clinic=self.clinic, name="Scout", species=Pet.Species.DOG)
        PetOwnership.objects.create(pet=pepper, owner=owner, is_primary=True)
        PetOwnership.objects.create(pet=pepper, owner=co_owner)
        PetOwnership.objects.create(pet=pepper, owner=former_owner, archived_at=now)
        PetOwnership.objects.create(pet=pepper, owner=self.other_owner)
        PetOwnership.objects.create(pet=scout, owner=owner, is_primary=True)
        # Scout still appears even after five earlier visits for Pepper.
        pepper_visits = [
            Visit.objects.create(pet=pepper, clinic=self.clinic, occurred_at=future, reason="Exam", status=status)
            for status in (Visit.Status.SCHEDULED, Visit.Status.CHECKED_IN) * 3
        ]
        last = Visit.objects.create(
            pet=scout, clinic=self.clinic, occurred_at=future, reason="Exam", status=Visit.Status.IN_PROGRESS,
        )
        unrelated = Pet.objects.create(clinic=self.clinic, name="Rex", species=Pet.Species.DOG)
        PetOwnership.objects.create(pet=unrelated, owner=former_owner, is_primary=True)
        Visit.objects.create(pet=unrelated, clinic=self.clinic, occurred_at=now - timedelta(days=1), reason="Past exam")
        for status in (Visit.Status.CANCELLED, Visit.Status.COMPLETED):
            Visit.objects.create(pet=unrelated, clinic=self.clinic, occurred_at=future, reason="Exam", status=status)
        Visit.objects.create(pet=unrelated, clinic=self.clinic, occurred_at=future, reason="Exam", archived_at=now)
        Visit.objects.create(pet=self.other_pet, clinic=self.other_clinic, occurred_at=future, reason="Exam")

        # Front desk sees every upcoming visit at their clinic (a vet sees only the visits assigned to them).
        self.client.force_login(self.staff)
        dashboard = self.client.get(API + "dashboard/").json()
        self.assertEqual([row["id"] for row in dashboard["upcoming_visits"]], [v.pk for v in pepper_visits] + [last.pk])
        self.assertEqual([row["id"] for row in dashboard["upcoming_pets"]], [pepper.pk, scout.pk])
        self.assertEqual([row["id"] for row in dashboard["upcoming_owners"]], [owner.pk, co_owner.pk])

        Visit.objects.filter(pk__in=[v.pk for v in pepper_visits]).update(status=Visit.Status.CANCELLED)
        dashboard = self.client.get(API + "dashboard/").json()
        self.assertEqual([row["id"] for row in dashboard["upcoming_pets"]], [scout.pk])
        self.assertEqual([row["id"] for row in dashboard["upcoming_owners"]], [owner.pk])

        Visit.objects.filter(pk=last.pk).update(status=Visit.Status.COMPLETED)
        dashboard = self.client.get(API + "dashboard/").json()
        for key in ("upcoming_visits", "upcoming_pets", "upcoming_owners"):
            self.assertEqual(dashboard[key], [])

    def test_upcoming_clinic_selection_does_not_change_directory_permissions(self):
        owner = Owner.objects.create(clinic=self.clinic, first_name="Pat", last_name="Park")
        pet = Pet.objects.create(clinic=self.clinic, name="Pepper", species=Pet.Species.DOG)
        PetOwnership.objects.create(pet=pet, owner=owner, is_primary=True)
        future = timezone.now() + timedelta(days=1)
        local = Visit.objects.create(pet=pet, clinic=self.clinic, occurred_at=future, reason="Exam")
        other = Visit.objects.create(pet=self.other_pet, clinic=self.other_clinic, occurred_at=future, reason="Exam",
                                     clinician=self.provider)

        self.client.force_login(self.admin)
        for visit, patient, contact in ((local, pet, owner), (other, self.other_pet, self.other_owner)):
            with self.subTest(clinic=visit.clinic_id):
                dashboard = self.client.get(API + "dashboard/", {"clinic_id": visit.clinic_id}).json()
                self.assertEqual([row["id"] for row in dashboard["upcoming_visits"]], [visit.pk])
                self.assertEqual([row["id"] for row in dashboard["upcoming_pets"]], [patient.pk])
                self.assertEqual([row["id"] for row in dashboard["upcoming_owners"]], [contact.pk])
        for directory, records in (("pets", (pet, self.other_pet)), ("owners", (owner, self.other_owner))):
            with self.subTest(directory=directory):
                self.assertEqual(
                    {row["id"] for row in self.client.get(API + f"{directory}/").json()},
                    {record.pk for record in records},
                )

        # A vet can't pick another clinic's upcoming visits, though they can look its records up (ADR-0047).
        self.client.force_login(self.provider)
        self.assertEqual(self.client.get(API + "dashboard/", {"clinic_id": self.other_clinic.pk}).status_code, 404)
        self.assertEqual(self.client.get(API + f"pets/{self.other_pet.pk}/").status_code, 200)
        self.assertEqual(self.client.get(API + f"owners/{self.other_owner.pk}/").status_code, 200)

        Profile.objects.filter(user=self.provider).update(clinic=self.other_clinic)
        dashboard = self.client.get(API + "dashboard/").json()
        self.assertEqual([row["id"] for row in dashboard["upcoming_pets"]], [self.other_pet.pk])
        self.assertEqual([row["id"] for row in dashboard["upcoming_owners"]], [self.other_owner.pk])

    def test_full_provider_to_owner_workflow_with_signed_medication_selection(self):
        provider, csrf = self.signed_in(self.provider)
        owner = self.create_owner(client=provider, csrf=csrf)
        pet = self.create_pet(owner, client=provider, csrf=csrf)
        self.assertEqual(owner["phone"], "+12695550100")
        self.assertEqual(owner["email"], "pat@example.test")
        self.assertEqual(pet["microchip_status"], "yes")
        self.assertEqual(pet["microchip_id"], "12345ABCDE")
        self.assertEqual(pet["reproductive_status_label"], "Spayed")
        self.assertIsNone(pet["date_of_birth"])
        self.assertEqual(pet["critical"]["allergies"]["text"], "Pollen\nDust")
        self.assertTrue(PetOwnership.objects.get(pet_id=pet["id"], owner_id=owner["id"]).is_primary)

        visit_response = self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "clinician_id": self.provider.pk,
            "brought_in_by_id": owner["id"],
            "entry_type": "checkup", "status": "completed", "occurred_at": timezone.now().isoformat(),
            "presenting_concern": "Annual checkup", "examination_findings": "Alert",
            "diagnostic_results": "Reviewed", "assessment": "Documented",
            "treatment": "No changes recorded", "follow_up": "Call to schedule", "notes": "Fictional test",
        }, client=provider, csrf=csrf)
        self.assertEqual(visit_response.status_code, 201, visit_response.content)
        visit = visit_response.json()
        self.assertEqual(visit["reason"], "Annual checkup")
        self.assertEqual(visit["author"], self.provider.username)
        scheduled = self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "clinician_id": self.provider.pk,
            "entry_type": "procedure", "status": "scheduled",
            "occurred_at": (timezone.now() + timedelta(days=7)).isoformat(),
            "reason": "Upcoming procedure",
        }, client=provider, csrf=csrf)
        self.assertEqual(scheduled.status_code, 201, scheduled.content)

        selection = {
            "name": "Sample veterinary medication", "active_ingredient": "Test ingredient",
            "fda_application_number": "000-000", "catalog_source": "openfda",
            "catalog_reference": "fictional-source-reference",
        }
        with patch("apps.medication_catalog.openfda.search", return_value=[selection]):
            search = provider.get("/api/medications/catalog/", {"q": "Sample veterinary"})
        self.assertEqual(search.status_code, 200, search.content)
        result = search.json()["results"][0]
        with patch("apps.medication_catalog.openfda.search", side_effect=AssertionError("Unexpected lookup")):
            saved = self.json_write("post", "medications/", {
                "pet_id": pet["id"], "visit_id": visit["id"], "catalog_id": result["id"],
                "directions": "Fictional clinician-entered directions", "status": "active",
            }, client=provider, csrf=csrf)
        self.assertEqual(saved.status_code, 201, saved.content)
        medication = saved.json()
        self.assertEqual(medication["name"], selection["name"])
        self.assertEqual(medication["active_ingredient"], selection["active_ingredient"])
        self.assertEqual(medication["catalog_source"], "openfda")
        self.assertEqual(medication["fda_application_number"], selection["fda_application_number"])
        self.assertEqual(medication["clinical_attention"], Medication.ClinicalAttention.NOT_REVIEWED)

        fresh, _ = self.signed_in(self.provider)
        refreshed = fresh.get(f"{API}pets/{pet['id']}/").json()
        self.assertEqual(refreshed["medications"][0]["id"], medication["id"])
        self.assertEqual(refreshed["weight_lbs"], "24.50")
        self.assertEqual(refreshed["reproductive_status"], "spayed")
        detail = fresh.get(f"{API}visits/{visit['id']}/").json()
        self.assertEqual(detail["diagnostic_results"], "Reviewed")
        self.assertEqual(detail["brought_in_by_id"], owner["id"])
        self.assertEqual(detail["medications"][0]["id"], medication["id"])
        dashboard = fresh.get(API + "dashboard/").json()
        self.assertEqual([p["id"] for p in dashboard["patients"]], [pet["id"]])
        self.assertEqual([o["id"] for o in dashboard["owners"]], [owner["id"]])
        self.assertEqual([v["id"] for v in dashboard["upcoming_visits"]], [scheduled.json()["id"]])
        self.assertEqual(dashboard["upcoming_visit_count"], 1)
        self.assertEqual(dashboard["recent_record_count"], 1)
        self.assertEqual([p["id"] for p in dashboard["recent_records"]], [pet["id"]])
        self.assertEqual(dashboard["recent_records"][0]["record_kind"], "medication")
        self.assertEqual(dashboard["recent_records"][0]["record_id"], medication["id"])
        activity = dashboard["recent_records"][0]["latest_clinical_activity"]
        self.assertEqual(activity["name"], medication["name"])
        self.assertIsNotNone(activity["date"])
        with patch("apps.medication_catalog.openfda.search", side_effect=AssertionError("Unexpected lookup")):
            edited = self.json_write("patch", f"medications/{medication['id']}/", {
                "name": medication["name"], "status": "inactive", "updated_at": medication["updated_at"],
            }, client=provider, csrf=csrf)
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertEqual(edited.json()["catalog_reference"], selection["catalog_reference"])
        self.assertFalse(edited.json()["active"])

        Owner.objects.filter(pk=owner["id"]).update(user=self.owner_account)
        owner_client, owner_csrf = self.signed_in(self.owner_account)
        self.assertEqual(owner_client.get(f"{API}pets/{pet['id']}/").status_code, 200)
        self.assertEqual(owner_client.get(f"{API}medications/{medication['id']}/").status_code, 200)
        self.assertEqual(owner_client.get(f"{API}owners/{owner['id']}/").status_code, 200)
        self.assertEqual(owner_client.get(f"{API}owners/{self.other_owner.pk}/").status_code, 404)
        self.assertEqual(owner_client.get(f"{API}pets/{self.other_pet.pk}/").status_code, 404)
        self.assertEqual(self.json_write("patch", f"visits/{visit['id']}/", {"notes": "unauthorized"},
                                        client=owner_client, csrf=owner_csrf).status_code, 403)
        self.assertEqual(self.json_write("delete", f"medications/{medication['id']}/",
                                        client=owner_client, csrf=owner_csrf).status_code, 403)
        self.assertEqual(self.json_write("post", "pets/", {"name": "unauthorized"},
                                        client=owner_client, csrf=owner_csrf).status_code, 403)

    def test_patch_and_archive_preserve_history_and_unknown_states(self):
        self.client.force_login(self.provider)
        owner = self.create_owner()
        pet = self.create_pet(owner)
        owner_path = f"owners/{owner['id']}/"
        pet_path = f"pets/{pet['id']}/"
        updated_owner = self.json_write("patch", owner_path, {"notes": "Updated contact notes"})
        self.assertEqual(updated_owner.status_code, 200, updated_owner.content)
        self.assertEqual(self.client.get(API + owner_path).json()["notes"], "Updated contact notes")

        updated = self.json_write("patch", pet_path, {
            "updated_at": pet["updated_at"], "critical": {"allergies": {"state": "absent"}},
        })
        self.assertEqual(updated.status_code, 200, updated.content)
        self.assertEqual(updated.json()["critical"]["allergies"], {"state": "absent", "text": ""})
        self.assertEqual(updated.json()["critical"]["chronic_conditions"]["state"], "unknown")
        self.assertEqual(HealthEntry.objects.filter(pet_id=pet["id"], archived_at__isnull=False).count(), 2)
        stale = self.json_write("patch", pet_path, {"updated_at": pet["updated_at"], "name": "Stale edit"})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(self.json_write("delete", owner_path).status_code, 409)

        med = self.json_write("post", "medications/", {
            "pet_id": pet["id"], "name": "Manual entry", "directions": "Clinician entered test data",
        })
        self.assertEqual(med.status_code, 201, med.content)
        medication_id = med.json()["id"]
        med_path = f"medications/{medication_id}/"
        inactive = self.json_write("patch", med_path, {"status": "inactive", "updated_at": med.json()["updated_at"]})
        self.assertEqual(inactive.status_code, 200, inactive.content)
        self.assertFalse(inactive.json()["active"])
        self.assertEqual(self.client.get(f"{API}medications/", {"pet_id": pet["id"]}).json()[0]["id"], medication_id)
        self.assertEqual(self.json_write("delete", med_path).status_code, 200)
        self.assertEqual(self.client.get(API + med_path).status_code, 404)
        self.assertIsNotNone(Medication.objects.get(pk=medication_id).archived_at)

        self.assertEqual(self.json_write("delete", pet_path).status_code, 200)
        self.assertEqual(self.json_write("delete", owner_path).status_code, 200)
        self.assertEqual(self.client.get(API + pet_path).status_code, 404)
        self.assertEqual(self.client.get(API + owner_path).status_code, 404)
        self.assertIsNotNone(Owner.objects.get(pk=owner["id"]).archived_at)
        self.assertIsNotNone(Pet.objects.get(pk=pet["id"]).archived_at)
        self.assertTrue(PetOwnership.objects.filter(pet_id=pet["id"], owner_id=owner["id"]).exists())

    def test_validation_and_relationships_reject_invalid_or_unscoped_writes(self):
        self.client.force_login(self.provider)
        self.assertEqual(self.json_write("post", "owners/", {"first_name": "Pat"}).status_code, 400)
        self.assertEqual(self.json_write("post", "owners/", {
            "first_name": "Pat", "last_name": "Taylor", "phone": "unknown",
        }).json()["errors"].keys(), {"phone"})
        self.assertEqual(self.json_write("post", "owners/", {
            "first_name": "Pat", "last_name": "Taylor", "clinic_id": self.other_clinic.pk,
        }).json()["errors"].keys(), {"clinic_id"})
        owner = self.create_owner()
        pet = self.create_pet(owner)
        self.assertEqual(self.json_write("patch", f"pets/{pet['id']}/", {
            "microchip_id": "short",
        }).json()["errors"].keys(), {"microchip_id"})
        self.assertEqual(self.json_write("patch", f"pets/{pet['id']}/", {
            "critical": {"allergies": {"state": "recorded", "text": ""}},
        }).json()["errors"].keys(), {"allergies"})
        self.assertEqual(self.json_write("post", "pets/", {
            "name": "Unscoped", "species": "dog", "owner_id": self.other_owner.pk,
        }).json()["errors"].keys(), {"owner_id"})
        visit = Visit.objects.create(
            pet=self.other_pet, clinic=self.other_clinic, clinician=self.other_provider,
            reason="Other clinic", occurred_at=timezone.now(),
        )
        payload = {"pet_id": pet["id"], "name": "Manual", "directions": "Test directions"}
        self.assertEqual(self.json_write("post", "medications/", {
            **payload, "visit_id": visit.pk,
        }).json()["errors"].keys(), {"visit_id"})
        self.assertEqual(self.json_write("post", "medications/", {
            **payload, "catalog_id": "tampered",
        }).json()["errors"].keys(), {"name"})
        self.assertEqual(self.json_write("post", "medications/", {
            **payload, "clinical_attention": "ROUTINE",
        }).status_code, 400)
        self.assertEqual(self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "clinician_id": self.other_provider.pk,
            "reason": "Checkup", "occurred_at": timezone.now().isoformat(),
        }).json()["errors"].keys(), {"clinician_id"})
        self.assertEqual(self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "reason": "Checkup",
            "occurred_at": "2026-01-01T13:30",
        }).json()["errors"].keys(), {"occurred_at"})
        # Another clinic's patient can be looked up and edited, but not archived or given a visit.
        other = self.client.get(f"{API}pets/{self.other_pet.pk}/")
        self.assertEqual(other.status_code, 200)
        self.assertEqual(other.json()["permissions"], {"update": True, "edit": True, "archive": False})
        self.assertFalse(other.json()["can_add_visit"])
        self.assertTrue(self.client.get(f"{API}pets/{pet['id']}/").json()["can_add_visit"])
        self.assertEqual(self.json_write("delete", f"pets/{self.other_pet.pk}/").status_code, 403)
        self.assertFalse(Medication.objects.exists())

    def test_access_requires_approval_and_admin_can_choose_any_clinic(self):
        self.assertEqual(self.client.get(API + "dashboard/").status_code, 401)
        self.client.force_login(self.unapproved)
        self.assertEqual(self.client.get(API + "dashboard/").status_code, 403)
        self.assertEqual(self.client.get(API + "options/").status_code, 403)
        response = self.json_write("post", "owners/", {"first_name": "Disallowed", "last_name": "Contact"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Owner.objects.filter(first_name="Disallowed").exists())
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(f"{API}pets/{self.other_pet.pk}/").status_code, 200)
        response = self.json_write("post", "owners/", {
            "first_name": "Admin", "last_name": "Entry", "clinic_id": self.other_clinic.pk,
        })
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["clinic_id"], self.other_clinic.pk)
        response = self.json_write("post", "clinics/", {"name": "New clinic"})
        self.assertEqual(response.status_code, 201, response.content)
        self.client.force_login(self.provider)
        self.assertEqual(self.json_write("patch", f"clinics/{self.clinic.pk}/", {"name": "Restricted"}).status_code, 403)
        options = self.client.get(API + "options/").json()
        self.assertEqual([clinic["id"] for clinic in options["clinics"]], [self.clinic.pk])
        self.assertEqual([user["id"] for user in options["clinicians"]], [self.provider.pk])

    def test_signed_in_provider_cannot_link_another_clinics_records(self):
        self.client.force_login(self.provider)
        owner = self.create_owner()
        pet = self.create_pet(owner)
        self.assertEqual(self.json_write("patch", f"pets/{pet['id']}/", {
            "owner_id": self.other_owner.pk,
        }).json()["errors"].keys(), {"owner_id"})
        self.assertEqual(self.json_write("post", "visits/", {
            "pet_id": self.other_pet.pk, "clinic_id": self.clinic.pk, "occurred_at": timezone.now().isoformat(),
            "reason": "Out of scope",
        }).json()["errors"].keys(), {"pet_id"})
        self.assertEqual(self.client.get(API + "medications/", {"pet_id": self.other_pet.pk}).status_code, 200)
        self.assertFalse(Visit.objects.filter(pet=self.other_pet).exists())
        self.assertEqual(PetOwnership.objects.filter(pet_id=pet["id"], archived_at__isnull=True).count(), 1)

    def test_front_desk_reads_every_clinic_and_edits_only_owner_information(self):
        self.client.force_login(self.provider)
        pet = self.create_pet(self.create_owner())
        self.client.force_login(self.staff)
        created = self.json_write("post", "owners/", {"first_name": "Front", "last_name": "Desk", "phone": "(269) 555-0199"})
        self.assertEqual(created.status_code, 201, created.content)
        owner = created.json()
        self.assertEqual(self.json_write("patch", f"owners/{owner['id']}/", {"notes": "Desk note"}).status_code, 200)
        other_owner_path = f"owners/{self.other_owner.pk}/"
        self.assertEqual(self.json_write("patch", other_owner_path, {"notes": "Desk note"}).status_code, 200)
        self.assertEqual(self.client.get(f"{API}pets/{self.other_pet.pk}/").status_code, 200)
        self.assertFalse(self.client.get(f"{API}pets/{pet['id']}/").json()["permissions"]["update"])
        for method, path, body in (
            ("post", "pets/", {"owner_id": owner["id"], "name": "Desk pet", "species": "dog"}),
            ("patch", f"pets/{pet['id']}/", {"notes": "Desk edit"}),
            ("delete", f"pets/{pet['id']}/", {}),
            ("delete", f"owners/{owner['id']}/", {}),
            ("post", "medications/", {"pet_id": pet["id"], "name": "Desk", "directions": "Desk"}),
            ("post", "visits/", {"pet_id": pet["id"], "reason": "Desk", "occurred_at": timezone.now().isoformat()}),
        ):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.json_write(method, path, body).status_code, 403)
        self.assertIsNone(Owner.objects.get(pk=owner["id"]).archived_at)
        self.assertFalse(Pet.objects.filter(name="Desk pet").exists())

    def test_secondary_owner_sees_own_contact_and_reassignment_archives_old_primary(self):
        self.client.force_login(self.provider)
        primary = self.create_owner()
        pet = self.create_pet(primary)
        secondary = Owner.objects.create(
            user=self.owner_account, clinic=self.clinic, first_name="Shared", last_name="Owner",
        )
        PetOwnership.objects.create(pet_id=pet["id"], owner=secondary)
        self.client.force_login(self.owner_account)
        data = self.client.get(f"{API}pets/{pet['id']}/").json()
        self.assertEqual(data["owner_id"], secondary.pk)
        self.assertEqual(data["owner_first_name"], "Shared")
        self.assertEqual(data["ownerships"], [{"owner_id": secondary.pk, "is_primary": False}])
        self.assertEqual(self.client.get(f"{API}owners/{primary['id']}/").status_code, 404)
        self.client.force_login(self.provider)
        response = self.json_write("patch", f"pets/{pet['id']}/", {"owner_id": secondary.pk})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(PetOwnership.objects.get(pet_id=pet["id"], owner=secondary).is_primary)
        self.assertIsNotNone(PetOwnership.objects.get(pet_id=pet["id"], owner_id=primary["id"]).archived_at)

    def test_record_mutations_enforce_csrf(self):
        client, _ = self.signed_in(self.provider)
        response = self.json_write("post", "owners/", {"first_name": "Missing", "last_name": "Token"}, client=client)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Owner.objects.filter(first_name="Missing").exists())

    def test_inconsistent_medication_links_never_expose_other_pet_or_archived_visits(self):
        self.client.force_login(self.provider)
        owner = self.create_owner()
        pet = self.create_pet(owner)
        same_clinic_pet = Pet.objects.create(name="Unlinked pet", clinic=self.clinic, species="cat")
        other_visit = Visit.objects.create(
            pet=same_clinic_pet, clinic=self.clinic, reason="Private visit", occurred_at=timezone.now(),
        )
        archived_visit = Visit.objects.create(
            pet_id=pet["id"], clinic=self.clinic, reason="Archived visit",
            occurred_at=timezone.now(), archived_at=timezone.now(),
        )
        invalid = Medication.objects.create(
            pet_id=pet["id"], visit=other_visit, name="Broken association", directions="Fixture",
        )
        Medication.objects.create(
            pet_id=pet["id"], visit=archived_visit, name="Hidden visit association", directions="Fixture",
        )
        standalone = Medication.objects.create(
            pet_id=pet["id"], name="Visible medication", directions="Fixture",
        )
        self.assertEqual(self.client.get(f"{API}visits/{other_visit.pk}/").json()["medications"], [])
        Owner.objects.filter(pk=owner["id"]).update(user=self.owner_account)
        self.client.force_login(self.owner_account)
        data = self.client.get(f"{API}pets/{pet['id']}/").json()
        self.assertEqual([item["id"] for item in data["medications"]], [standalone.pk])
        self.assertEqual(self.client.get(f"{API}medications/{invalid.pk}/").status_code, 404)


class OwnerSelfServiceTests(TestCase):
    """ADR-0050: a pet owner edits their own contact details, and nothing else."""

    @classmethod
    def setUpTestData(cls):
        cls.clinic = Clinic.objects.create(name="Self-service Clinic")
        cls.account = account("self-owner", Profile.Role.PET_OWNER)
        cls.account.email = "self.owner@example.test"
        cls.account.save()
        cls.owner = Owner.objects.create(clinic=cls.clinic, user=cls.account, first_name="Robin", last_name="Self",
                                         phone="+12695550150", email="self.owner@example.test", notes="Clinic note.")
        cls.neighbour = Owner.objects.create(clinic=cls.clinic, first_name="Sam", last_name="Next", phone="+12695550151")
        account("other-user", Profile.Role.PET_OWNER).__class__.objects.filter(username="other-user").update(
            email="taken@example.test")

    def setUp(self):
        self.client.force_login(self.account)

    def patch(self, owner, data):
        return self.client.patch(f"{API}owners/{owner.pk}/", json.dumps(data), content_type="application/json")

    def test_owner_edits_own_contact_details_and_signs_in_with_the_new_email(self):
        detail = self.client.get(f"{API}owners/{self.owner.pk}/").json()
        self.assertEqual(detail["permissions"], {"update": True, "edit": True, "archive": False})
        session = self.client.get(f"{API}session/").json()
        self.assertEqual(session["user"]["owner_id"], self.owner.pk)
        self.assertTrue(session["permissions"]["owners_edit"])
        self.assertFalse(session["permissions"]["owners_create"])
        response = self.patch(self.owner, {
            "phone": "(269) 555-0177", "address": "12 Fictional Lane", "email": "New.Address@example.test",
            "emergency_contact_name": "Kit Self", "emergency_contact_phone": "269-555-0178",
        })
        self.assertEqual(response.status_code, 200, response.content)
        self.owner.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual((self.owner.phone, self.owner.address), ("+12695550177", "12 Fictional Lane"))
        self.assertEqual(self.account.email, "new.address@example.test")
        self.assertEqual(self.owner.notes, "Clinic note.")
        self.client.logout()
        signed_in = self.client.post(f"{API}login/", {"login": "new.address@example.test", "password": PASSWORD},
                                     content_type="application/json")
        self.assertEqual(signed_in.status_code, 200, signed_in.content)

    def test_owner_cannot_change_notes_add_owners_archive_or_reach_other_owners(self):
        refused = self.patch(self.owner, {"notes": "Changed by the owner"})
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(set(refused.json()["errors"]), {"notes"})
        self.assertEqual(self.patch(self.neighbour, {"phone": "269-555-0199"}).status_code, 404)
        created = self.client.post(f"{API}owners/", json.dumps({"first_name": "New", "last_name": "Owner"}),
                                   content_type="application/json")
        self.assertEqual(created.status_code, 403)
        self.assertEqual(self.client.delete(f"{API}owners/{self.owner.pk}/").status_code, 403)
        taken = self.patch(self.owner, {"email": "taken@example.test"})
        self.assertEqual(taken.status_code, 400)
        self.assertEqual(set(taken.json()["errors"]), {"email"})
        self.owner.refresh_from_db()
        self.assertEqual((self.owner.notes, self.owner.email), ("Clinic note.", "self.owner@example.test"))
        self.assertIsNone(self.owner.archived_at)
        self.assertFalse(Owner.objects.filter(first_name="New").exists())
