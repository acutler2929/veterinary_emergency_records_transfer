from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from .access import get_access
from .models import Clinic, ProfileRole


@override_settings(DEBUG=True, VERT_SEED_DEVELOPMENT_ACCOUNT=True)
class DevelopmentSeedTests(TestCase):
    def seed(self):
        call_command('seed_demo', development_account_only=True, stdout=StringIO())

    def test_seeds_a_hashed_scoped_veterinarian_and_preserves_it_on_restart(self):
        self.seed()
        user = get_user_model().objects.get(username='vert')
        self.assertTrue(user.check_password('vert'))
        self.assertNotEqual(user.password, 'vert')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.profile.clinic.name, 'VERT Demo Clinic')
        self.assertEqual(get_access(user).role, ProfileRole.VETERINARIAN)
        self.assertTrue(get_access(user).permissions['visits_create'])
        self.assertFalse(get_access(user).permissions['clinics_create'])

        user.set_password('changed-locally')
        user.save()
        self.seed()
        user.refresh_from_db()
        self.assertTrue(user.check_password('changed-locally'))
        self.assertEqual(Clinic.objects.filter(name='VERT Demo Clinic').count(), 1)

    def test_existing_account_is_never_approved_or_overwritten(self):
        user = get_user_model().objects.create_user('vert', password='existing-local-password')
        self.seed()
        user.refresh_from_db()
        self.assertTrue(user.check_password('existing-local-password'))
        self.assertIsNone(user.profile.approved_at)
        self.assertIsNone(get_access(user).role)
        self.assertFalse(Clinic.objects.exists())

    def test_explicit_development_flags_are_both_required(self):
        with self.settings(DEBUG=False):
            self.seed()
        with self.settings(VERT_SEED_DEVELOPMENT_ACCOUNT=False):
            self.seed()
        self.assertFalse(get_user_model().objects.filter(username='vert').exists())

    def test_credential_and_existing_session_stop_working_outside_development(self):
        self.seed()
        self.assertTrue(self.client.login(username='vert', password='vert'))
        self.assertEqual(self.client.get('/api/frontend/session/').json()['role'], 'veterinarian')
        with self.settings(DEBUG=False):
            self.assertIsNone(self.client.get('/api/frontend/session/').json()['user'])
            self.assertFalse(self.client.login(username='vert', password='vert'))
