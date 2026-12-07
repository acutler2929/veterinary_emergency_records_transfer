from django.utils.dateparse import parse_datetime

from .models import Profile, Visit
from .tests_final_records import FinalRecordFixture
from .tests_frontend_records import account


class RecordMetamorphicTests(FinalRecordFixture):
    def test_mr3_clinic_b_visit_leaves_clinic_a_dashboard_unchanged_but_is_found_in_lookup(self):
        self.client.force_login(self.provider_a)
        local = self.create_visit(self.pet_a)
        source_list = self.get_data("visits/")
        source_dashboard = self.get_data("dashboard/")
        self.assertEqual([row["id"] for row in source_list], [local["id"]])
        self.assertEqual(source_dashboard["upcoming_visit_count"], 1)

        self.client.force_login(self.provider_b)
        other = self.create_visit(self.pet_b)
        self.assertEqual({row["id"] for row in self.get_data("visits/")}, {local["id"], other["id"]})
        self.assertEqual(self.get_data("dashboard/")["upcoming_visit_count"], 1)
        self.client.force_login(self.provider_a)
        followup_list = self.get_data("visits/")
        followup_dashboard = self.get_data("dashboard/")
        # The Visits lookup covers every clinic; the dashboard stays on clinic A.
        self.assertEqual({row["id"] for row in followup_list}, {local["id"], other["id"]})
        self.assertEqual(followup_dashboard["upcoming_visits"], source_dashboard["upcoming_visits"])
        self.assertEqual(followup_dashboard["upcoming_visit_count"], source_dashboard["upcoming_visit_count"])

    def test_mr4_teammate_activity_leaves_personal_recents_unchanged(self):
        self.client.force_login(self.provider_a)
        own = self.create_visit(self.pet_a, status="completed", occurred_at=self.now.isoformat())
        source = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([(row["id"], row["record_id"]) for row in source], [(self.pet_a.pk, own["id"])])

        colleague = account("fixture-a-colleague", Profile.Role.VETERINARIAN, clinic=self.clinic_a)
        self.client.force_login(colleague)
        self.assertEqual(self.get_data("dashboard/")["recent_records"], [])
        teammate_visit = self.create_visit(
            self.pet_a2, status="completed", occurred_at=self.now.isoformat(), clinician_id=self.provider_a.pk,
        )
        teammate_recent = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([row["record_id"] for row in teammate_recent], [teammate_visit["id"]])
        self.client.force_login(self.provider_a)
        followup = self.get_data("dashboard/")["recent_records"]
        self.assertEqual(followup, source)

    def test_mr6_request_identity_cannot_change_authenticated_assignment(self):
        self.client.force_login(self.provider_a)
        payload = self.visit_payload(self.pet_a)
        source = self.write("post", "visits/", payload)
        self.assertEqual(source.status_code, 201, source.content)
        visit_id = source.json()["id"]
        self.assertEqual(source.json()["clinic_id"], self.clinic_a.pk)
        self.assertEqual(source.json()["clinician_id"], self.provider_a.pk)

        for field, other_id in (("clinic_id", self.clinic_b.pk), ("clinician_id", self.teammate.pk)):
            with self.subTest(field=field):
                followup = self.write("post", "visits/", {**payload, field: other_id})
                self.assertEqual(followup.status_code, 400, followup.content)
                self.assertEqual(set(followup.json()["errors"]), {field})
        self.assertEqual(list(Visit.objects.values_list("id", "clinic_id", "clinician_id", "created_by_id")), [
            (visit_id, self.clinic_a.pk, self.provider_a.pk, self.provider_a.pk),
        ])

    def test_mr7_eligible_local_visit_adds_one_to_upcoming_count(self):
        self.client.force_login(self.provider_a)
        existing = self.create_visit(self.pet_a2)
        source = self.get_data("dashboard/")
        source_ids = [row["id"] for row in source["upcoming_visits"]]
        self.assertEqual(source_ids, [existing["id"]])
        self.assertEqual(source["upcoming_visit_count"], 1)

        added = self.create_visit(self.pet_a)
        followup = self.get_data("dashboard/")
        followup_ids = [row["id"] for row in followup["upcoming_visits"]]
        self.assertCountEqual(followup_ids, [*source_ids, added["id"]])
        self.assertEqual(followup["upcoming_visit_count"], source["upcoming_visit_count"] + 1)

    def test_mr8_retrieved_visit_preserves_saved_clinical_information(self):
        self.client.force_login(self.provider_a)
        clinical = {
            "entry_type": "checkup", "status": "completed", "presenting_concern": "Fictional routine review",
            "reason": "Fictional review", "result": "Fictional result", "pre_visit_notes": "Reported resting",
            "examination_findings": "Alert", "diagnostic_results": "Sample reviewed", "assessment": "Stable",
            "treatment": "Observation", "follow_up": "Contact clinic", "notes": "Fictional note\nSecond line",
            "brought_in_by_id": self.owner_a.pk,
        }
        source = self.create_visit(self.pet_a, occurred_at=self.now.isoformat(), **clinical)
        self.client.force_login(self.teammate)
        followup = self.get_data(f"visits/{source['id']}/")
        for record in (source, followup):
            self.assertEqual({name: record[name] for name in clinical}, clinical)
            self.assertEqual(parse_datetime(record["occurred_at"]), self.now)
            self.assertEqual(record["pet_id"], self.pet_a.pk)
            self.assertEqual(record["clinic_id"], self.clinic_a.pk)
            self.assertEqual(record["clinician_id"], self.provider_a.pk)
            self.assertEqual(record["author"], self.provider_a.username)
