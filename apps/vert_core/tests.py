from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from .models import Clinic, Medication, Owner, Pet, PetOwnership, Profile, Visit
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

    def test_provider_sees_only_clinic_records(self):
        access = get_access(self.provider)
        self.assertTrue(access.can_write)
        self.assertQuerySetEqual(access.owners(), [self.owner])
        self.assertQuerySetEqual(access.pets(), [self.pet])
        self.assertQuerySetEqual(access.visits(), [self.visit])
        self.assertQuerySetEqual(access.medications(), [self.medication])
        self.assertFalse(access.permissions["clinics_create"])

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


class LegacyMigrationTests(TransactionTestCase):
    def test_preserves_legacy_rows_and_requires_fresh_approval(self):
        previous = [("vert_core", "0010_remove_user_user_permissions")]
        current = [("vert_core", "0012_migrate_legacy_access")]
        executor = MigrationExecutor(connection)
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(current))
        executor.migrate(previous)
        apps = executor.loader.project_state(previous).apps

        accounts = apps.get_model("auth", "User")
        owner = accounts.objects.create(
            username="legacy_owner", first_name="Jamie", last_name="Carter", email="Owner@EXAMPLE.TEST",
        )
        provider = accounts.objects.create(username="legacy_provider")
        profiles = apps.get_model("vert_core", "Profile")
        profiles.objects.create(user=owner, role="pet owner")
        profiles.objects.create(user=provider, role="medical provider")
        legacy_owners = apps.get_model("vert_core", "PetOwner")
        legacy_owners.objects.create(user=owner, home_address="Test address", emergency_contact_phone="local-only")
        apps.get_model("vert_core", "User").objects.create(user=owner, user_name="Historical pet")

        MigrationExecutor(connection).migrate(current)

        self.assertEqual(Profile.objects.get(user_id=owner.pk).role, Profile.Role.PET_OWNER)
        provider_profile = Profile.objects.get(user_id=provider.pk)
        self.assertEqual(provider_profile.role, Profile.Role.CLINIC_STAFF)
        self.assertIsNone(provider_profile.approved_at)
        self.assertIsNone(provider_profile.clinic_id)
        self.assertFalse(get_access(get_user_model().objects.get(pk=provider.pk)).can_read)
        migrated_owner = Owner.objects.get(user_id=owner.pk)
        self.assertEqual(migrated_owner.email, "owner@example.test")
        self.assertEqual(migrated_owner.address, "Test address")
        self.assertEqual(migrated_owner.emergency_contact_phone, "")
        apps = MigrationExecutor(connection).loader.project_state(current).apps
        self.assertTrue(apps.get_model("vert_core", "User").objects.filter(user_name="Historical pet").exists())
        self.assertEqual(apps.get_model("vert_core", "PetOwner").objects.get(user_id=owner.pk).emergency_contact_phone, "local-only")
