from datetime import date, timedelta
from importlib import import_module
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from .migration_compat import JAKES_TEST_CHECKPOINT
from .models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Profile, Visit
from .roles import get_access


class RecordScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        accounts = get_user_model().objects
        origin = Clinic.objects.create(name="Origin Clinic")
        other = Clinic.objects.create(name="Other Clinic")

        cls.provider = accounts.create_user(username="provider")
        cls.provider.profile.clinic = origin
        cls.provider.profile.role = Profile.Role.CLINIC_STAFF
        cls.provider.profile.approved_at = timezone.now()
        cls.provider.profile.save()

        cls.owner_account = accounts.create_user(username="owner")
        cls.owner_account.profile.role = Profile.Role.PET_OWNER
        cls.owner_account.profile.approved_at = timezone.now()
        cls.owner_account.profile.save()
        cls.owner = Owner.objects.create(
            user=cls.owner_account, first_name="Jamie", last_name="Carter", clinic=origin,
        )
        other_owner = Owner.objects.create(first_name="Riley", last_name="Carter", clinic=other)
        cls.pet = Pet.objects.create(name="Mochi", species=Pet.Species.DOG, clinic=origin)
        cls.other_pet = Pet.objects.create(name="Mango", species=Pet.Species.CAT, clinic=other)
        cls.ownership = PetOwnership.objects.create(pet=cls.pet, owner=cls.owner, is_primary=True)
        PetOwnership.objects.create(pet=cls.other_pet, owner=other_owner, is_primary=True)
        now = timezone.now()
        cls.visit = Visit.objects.create(pet=cls.pet, clinic=origin, occurred_at=now, reason="Checkup")
        cls.other_visit = Visit.objects.create(
            pet=cls.pet, clinic=other, occurred_at=now, reason="Outside clinic record",
        )
        cls.medication = Medication.objects.create(pet=cls.pet, name="Test medication", directions="Recorded")
        Medication.objects.create(
            pet=cls.pet, visit=cls.other_visit, name="Outside clinic medication", directions="Recorded",
        )

    def test_front_desk_looks_up_every_clinic_but_edits_only_owners(self):
        access = get_access(self.provider)
        self.assertTrue(access.can_write)
        self.assertEqual(set(access.owners()), set(Owner.objects.all()))
        self.assertEqual(set(access.pets()), {self.pet, self.other_pet})
        self.assertEqual(set(access.visits()), {self.visit, self.other_visit})
        self.assertEqual(set(access.medications()), set(Medication.objects.all()))
        self.assertEqual(
            {key for key, allowed in access.permissions.items() if allowed and key.endswith(("_create", "_edit"))},
            {"owners_create", "owners_edit"},
        )
        self.assertTrue(access.can_edit(self.owner))
        self.assertFalse(access.can_edit(self.pet))
        self.assertFalse(access.can_edit(self.visit))
        self.assertFalse(access.can_archive(self.owner))

    def test_vet_edits_every_clinic_but_visits_and_archives_stay_in_their_clinic(self):
        vet = get_user_model().objects.create_user(username="vet")
        vet.profile.clinic = self.provider.profile.clinic
        vet.profile.role = Profile.Role.VETERINARIAN
        vet.profile.approved_at = timezone.now()
        vet.profile.save()
        access = get_access(vet)
        self.assertEqual(set(access.pets()), {self.pet, self.other_pet})
        self.assertFalse(access.permissions["clinics_create"])
        self.assertTrue(access.permissions["visits_create"])
        outside_medication = Medication.objects.get(visit=self.other_visit)
        self.assertTrue(access.can_edit(self.other_pet))
        self.assertTrue(access.can_edit(self.visit))
        self.assertFalse(access.can_edit(self.other_visit))
        self.assertTrue(access.can_edit(self.medication))
        self.assertFalse(access.can_edit(outside_medication))
        self.assertTrue(access.can_archive(self.pet))
        self.assertFalse(access.can_archive(self.other_pet))
        self.assertFalse(access.can_archive(outside_medication))
        self.assertEqual(set(access.editable_visits()), {self.visit})

    def test_unapproved_or_future_approval_has_no_access(self):
        for approved_at in (None, timezone.now() + timedelta(days=1)):
            with self.subTest(approved_at=approved_at):
                self.provider.profile.approved_at = approved_at
                self.assertFalse(get_access(self.provider).can_read)

    def test_provider_loses_access_if_clinic_archives(self):
        self.provider.profile.clinic.archived_at = timezone.now()
        self.provider.profile.clinic.save()
        self.assertFalse(get_access(self.provider).can_read)
        self.assertFalse(get_access(self.provider).pets().exists())

    def test_owner_reads_only_their_profile_and_pets(self):
        access = get_access(self.owner_account)
        self.assertFalse(access.can_write)
        self.assertQuerySetEqual(access.owners(), [self.owner])
        self.assertQuerySetEqual(access.pets(), [self.pet])
        self.assertEqual(set(access.visits()), {self.visit, self.other_visit})
        self.assertFalse(access.clinics().exists())
        self.assertFalse(access.permissions["pets_edit"])

    def test_archived_ownership_revokes_pet_access(self):
        self.ownership.archived_at = timezone.now()
        self.ownership.save()
        self.assertFalse(get_access(self.owner_account).pets().exists())

    def test_superuser_may_access_all_clinics(self):
        superuser = get_user_model().objects.create_user(username="root", is_superuser=True)
        access = get_access(superuser)
        self.assertTrue(access.is_admin)
        self.assertEqual(set(access.pets()), {self.pet, self.other_pet})
        self.assertTrue(access.permissions["clinics_edit"])


LEGACY_BASE = [("vert_core", "0010_remove_user_user_permissions")]
JAKES_TEST_LATEST = [("vert_core", "0012_migrate_legacy_access")]
GAGE_LATEST = [("vert_core", "0018_health_entry_visit_medication")]
PRE_SPAYED = [("vert_core", "0021_profile_requested_clinic")]
CURRENT_SCHEMA = [("vert_core", "0022_pet_spayed_reproductive_status")]


class LegacyMigrationTests(TransactionTestCase):
    def setUp(self):
        self.addCleanup(self.restore_current_schema)

    @staticmethod
    def restore_current_schema():
        MigrationExecutor(connection).migrate(CURRENT_SCHEMA)
        recorder = MigrationRecorder(connection)
        for app, name in JAKES_TEST_CHECKPOINT:
            recorder.record_unapplied(app, name)

    @staticmethod
    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def test_spayed_migration_keeps_historical_reproductive_status_values(self):
        previous = self.migrate(PRE_SPAYED)
        pets = previous.get_model("vert_core", "Pet").objects
        historical = pets.create(
            name="Fictional historical patient", species="cat", sex="female", reproductive_status="neutered",
        )
        current = self.migrate(CURRENT_SCHEMA)
        pets = current.get_model("vert_core", "Pet").objects
        preserved = pets.get(pk=historical.pk)
        self.assertEqual((preserved.sex, preserved.reproductive_status), ("female", "neutered"))
        spayed = pets.create(name="Fictional new patient", species="cat", sex="female", reproductive_status="spayed")
        self.assertEqual(pets.get(pk=spayed.pk).get_reproductive_status_display(), "Spayed")

    def test_shared_baseline_role_text_does_not_approve_legacy_accounts(self):
        legacy = self.migrate(LEGACY_BASE)
        accounts = legacy.get_model("auth", "User").objects
        legacy_profiles = legacy.get_model("vert_core", "Profile").objects
        admin = accounts.create(username="legacy_admin")
        provider = accounts.create(username="legacy_provider")
        legacy_profiles.create(user=admin, role="admin")
        legacy_profiles.create(user=provider, role="medical provider")

        self.migrate(CURRENT_SCHEMA)

        for account_id, role in ((admin.pk, Profile.Role.ADMIN), (provider.pk, Profile.Role.VETERINARIAN)):
            with self.subTest(role=role):
                account = get_user_model().objects.get(pk=account_id)
                self.assertEqual(account.profile.role, role)
                self.assertIsNone(account.profile.approved_at)
                self.assertIsNone(account.profile.approved_by_id)
                self.assertFalse(get_access(account).can_read)

    def test_previous_jakes_test_checkpoint_retains_data_and_permissions(self):
        previous = self.migrate(LEGACY_BASE)
        accounts = previous.get_model("auth", "User")
        owner_account = accounts.objects.create(
            username="legacy_owner", first_name="Jamie", last_name="Carter", email="Owner@EXAMPLE.TEST",
        )
        provider_account = accounts.objects.create(username="legacy_provider")
        admin_account = accounts.objects.create(username="unapproved_legacy_admin")
        profiles = previous.get_model("vert_core", "Profile")
        profiles.objects.create(user=owner_account, role="pet owner")
        profiles.objects.create(user=provider_account, role="medical provider")
        profiles.objects.create(user=admin_account, role="admin")
        previous.get_model("vert_core", "PetOwner").objects.create(
            user=owner_account, home_address="Test address", emergency_contact_phone="local-only",
        )
        previous.get_model("vert_core", "MedicalProvider").objects.create(
            user=provider_account, clinic_name="Historical clinic name",
        )
        previous.get_model("vert_core", "User").objects.create(user=owner_account, user_name="Historical pet")

        load_disk = MigrationLoader.load_disk

        def load_old_jakes_test(loader):
            load_disk(loader)
            for key in list(loader.disk_migrations):
                if key[0] == "vert_core" and key[1] > LEGACY_BASE[0][1]:
                    del loader.disk_migrations[key]
            for app, name in JAKES_TEST_CHECKPOINT:
                module = import_module(f"apps.vert_core.migration_history.{name}")
                loader.disk_migrations[(app, name)] = module.Migration(name, app)

        with patch.object(MigrationLoader, "load_disk", load_old_jakes_test):
            old = self.migrate(JAKES_TEST_LATEST)

        clinic = old.get_model("vert_core", "Clinic").objects.create(name="Approved test clinic")
        owner = old.get_model("vert_core", "Owner").objects.get(user_id=owner_account.pk)
        owner.clinic = clinic
        owner.save()
        pet = old.get_model("vert_core", "Pet").objects.create(
            clinic=clinic, name="Previous pet", species="dog", age="5 years", adopted=None,
        )
        relationship = old.get_model("vert_core", "PetOwnership").objects.create(
            pet=pet, owner=owner, is_primary=True,
        )
        visit = old.get_model("vert_core", "Visit").objects.create(
            pet=pet, clinic=clinic, occurred_at=timezone.now(), reason="Previous visit",
        )
        medication = old.get_model("vert_core", "Medication").objects.create(
            pet=pet, visit=visit, name="Previous medication", directions="Test record",
            catalog_source="openfda", catalog_reference="sample-reference",
        )
        health = old.get_model("vert_core", "HealthEntry").objects.create(
            pet=pet, category="allergy", name="Historical observation",
        )

        current = self.migrate(CURRENT_SCHEMA)
        self.assertEqual(Profile.objects.get(user_id=owner_account.pk).role, Profile.Role.PET_OWNER)
        provider = Profile.objects.get(user_id=provider_account.pk)
        self.assertEqual(provider.role, Profile.Role.CLINIC_STAFF)
        self.assertIsNone(provider.approved_at)
        self.assertIsNone(Profile.objects.get(user_id=admin_account.pk).approved_at)
        self.assertEqual(get_user_model().objects.get(pk=owner_account.pk).email, "owner@example.test")
        result_owner = Owner.objects.get(pk=owner.pk)
        self.assertEqual(result_owner.clinic_id, clinic.pk)
        self.assertEqual(result_owner.address, "Test address")
        result_pet = Pet.objects.get(pk=pet.pk)
        self.assertEqual(result_pet.age, "5 years")
        self.assertIsNone(result_pet.adopted)
        self.assertIsNone(result_pet.date_of_birth)
        self.assertEqual(result_pet.clinic_id, clinic.pk)
        self.assertTrue(PetOwnership.objects.get(pk=relationship.pk).is_primary)
        self.assertEqual(Visit.objects.get(pk=visit.pk).reason, "Previous visit")
        self.assertEqual(Medication.objects.get(pk=medication.pk).catalog_reference, "sample-reference")
        self.assertEqual(HealthEntry.objects.get(pk=health.pk).name, "Historical observation")
        self.assertTrue(current.get_model("vert_core", "User").objects.filter(user_name="Historical pet").exists())
        self.assertEqual(
            current.get_model("vert_core", "PetOwner").objects.get(user_id=owner_account.pk).emergency_contact_phone,
            "local-only",
        )
        archive_migration = import_module("apps.vert_core.migrations.0014_delete_medicalprovider")
        archive = archive_migration.archive_table(connection)

        def remove_fixture_archive():
            # The normal Django flush only knows about model tables.
            with connection.cursor() as cursor:
                cursor.execute(f"DROP TABLE IF EXISTS {archive}")

        self.addCleanup(remove_fixture_archive)
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT clinic_name FROM {archive} WHERE user_id = %s", [provider_account.pk])
            self.assertEqual(cursor.fetchone(), ("Historical clinic name",))
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.loader.graph.leaf_nodes("vert_core"), CURRENT_SCHEMA)
        self.assertFalse(executor.migration_plan(CURRENT_SCHEMA))

    def test_gage_checkpoint_uses_unambiguous_scope_and_keeps_all_owners(self):
        gage = self.migrate(GAGE_LATEST)
        accounts = gage.get_model("auth", "User").objects
        approved_admin = accounts.create(username="approved_gage_admin")
        reviewer = accounts.create(username="gage_admin_reviewer")
        approval = timezone.now()
        gage.get_model("vert_core", "Profile").objects.create(
            user=approved_admin, role="admin", approved_at=approval, approved_by=reviewer,
        )
        clinics = gage.get_model("vert_core", "Clinic").objects
        first_clinic = clinics.create(name="First test clinic")
        second_clinic = clinics.create(name="Second test clinic")
        owners = gage.get_model("vert_core", "Owner").objects
        primary = owners.create(first_name="Pat", last_name="One", phone="+12695550101")
        secondary = owners.create(first_name="Pat", last_name="Two", phone="+12695550102")
        pets = gage.get_model("vert_core", "Pet").objects
        first_pet = pets.create(name="One clinic", date_of_birth=date(2022, 1, 1), species="dog")
        second_pet = pets.create(name="Two clinics", date_of_birth=date(2023, 1, 1), species="cat")
        links = gage.get_model("vert_core", "PetOwnership").objects
        first_link = links.create(owner=primary, pet=first_pet, is_primary=True)
        second_link = links.create(owner=secondary, pet=first_pet, is_primary=True)
        links.create(owner=secondary, pet=second_pet, is_primary=True)

        visits = gage.get_model("vert_core", "Visit").objects
        for pet, clinic in ((first_pet, first_clinic), (second_pet, first_clinic), (second_pet, second_clinic)):
            visits.create(pet=pet, clinic=clinic, occurred_at=timezone.now(), reason="Gage record")

        self.migrate(CURRENT_SCHEMA)
        admin = get_user_model().objects.get(pk=approved_admin.pk)
        self.assertEqual(admin.profile.approved_at, approval)
        self.assertEqual(admin.profile.approved_by_id, reviewer.pk)
        self.assertTrue(get_access(admin).is_admin)
        self.assertEqual(Pet.objects.get(pk=first_pet.pk).clinic_id, first_clinic.pk)
        self.assertIsNone(Pet.objects.get(pk=second_pet.pk).clinic_id)
        self.assertEqual(Owner.objects.get(pk=primary.pk).clinic_id, first_clinic.pk)
        self.assertIsNone(Owner.objects.get(pk=secondary.pk).clinic_id)
        self.assertTrue(PetOwnership.objects.get(pk=first_link.pk).is_primary)
        self.assertFalse(PetOwnership.objects.get(pk=second_link.pk).is_primary)
        self.assertIsNone(PetOwnership.objects.get(pk=second_link.pk).archived_at)
        self.assertEqual(Visit.objects.count(), 3)
