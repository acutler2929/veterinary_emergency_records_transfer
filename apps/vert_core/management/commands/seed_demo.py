import getpass
from datetime import datetime, time, timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from apps.vert_core import services
from apps.vert_core.models import Clinic, Medication, Owner, Pet, PetOwnership, Profile, User, Visit
from apps.vert_core.normalize import normalize_phone

DEMO_ACCOUNTS = [
    ('demo_owner', Profile.Role.PET_OWNER),
    ('demo_owner2', Profile.Role.PET_OWNER),
    ('demo_provider', Profile.Role.VETERINARIAN),
    ('demo_admin', Profile.Role.ADMIN),
]
APPROVED_ROLES = {Profile.Role.VETERINARIAN, Profile.Role.ADMIN}

DEMO_RECORDS = [
    ('demo_owner', 'Biscuit', 'Fictional demo pet. Not a real patient.'),
    ('demo_owner', 'Pepper', 'Fictional demo pet. Not a real patient.'),
    ('demo_owner2', 'Mango', 'Fictional demo pet. Not a real patient.'),
    (None, 'Unclaimed stray', 'Fictional record with no owner.'),
]

DEMO_CLINIC = {'name': 'Maple Street Demo Animal Clinic', 'phone': '+12695550150',
               'address': '100 Maple Street, Kalamazoo, MI (fictional)'}

DEMO_OWNERS = {
    'dana': {'first_name': 'Dana', 'last_name': 'Whitfield', 'phone': '269-555-0111',
             'email': 'dana.whitfield@example.com'},
    'marcus': {'first_name': 'Marcus', 'last_name': 'Ortega', 'phone': '269-555-0112',
               'email': 'marcus.ortega@example.com'},
    'priya': {'first_name': 'Priya', 'last_name': 'Nair', 'phone': '269-555-0113',
              'email': 'priya.nair@example.com', 'emergency_contact_name': 'Dev Nair',
              'emergency_contact_phone': '269-555-0114'},
}
DEMO_OWNER_ACCOUNTS = {'dana': 'demo_owner', 'marcus': 'demo_owner2'}

DEMO_PETS = {
    'juniper': (['dana', 'marcus'], 9 * 365,
                {'name': 'Juniper', 'species': 'dog', 'breed': 'Labrador mix', 'sex': 'female',
                 'reproductive_status': 'neutered', 'weight_lbs': '62.40', 'microchip_status': 'yes',
                 'microchip_id': 'DEMO000000001', 'notes': 'Fictional demo pet. Not a real patient.'},
                {'allergy': ('recorded', ['Chicken', 'Penicillin']),
                 'chronic_condition': ('recorded', ['Osteoarthritis'])}),
    'clementine': (['marcus'], 4 * 365,
                   {'name': 'Clementine', 'species': 'cat', 'breed': 'Domestic shorthair', 'sex': 'female',
                    'reproductive_status': 'neutered', 'microchip_status': 'yes', 'microchip_id': 'DEMO000000002',
                    'notes': 'Fictional demo pet. Not a real patient.'},
                   {'allergy': ('absent', []), 'chronic_condition': ('absent', [])}),
    'atlas': (['priya'], 2 * 365,
              {'name': 'Atlas', 'species': 'dog', 'breed': 'German shepherd', 'sex': 'male',
               'reproductive_status': 'intact', 'microchip_status': 'yes', 'microchip_id': 'DEMO000000003',
               'notes': 'Fictional demo pet. Not a real patient.'},
              {'allergy': ('recorded', ['Flea bites'])}),
    'waffles': (['priya'], 400,
                {'name': 'Waffles', 'species': 'rabbit', 'is_birth_date_estimated': True,
                 'microchip_status': 'yes', 'microchip_id': 'DEMO000000004',
                 'notes': 'Fictional demo pet. Not a real patient.'},
                {}),  # both states stay unknown
}

DEMO_VISITS = {
    'juniper_wellness': ('juniper', 'dana', -120, 9, {
        'entry_type': 'checkup', 'status': 'completed', 'reason': 'Annual wellness exam',
        'result': 'Healthy; vaccines brought up to date.', 'examination_findings': 'Mild stiffness in hips.'}),
    'juniper_limp': ('juniper', 'marcus', -30, 14, {
        'entry_type': 'visit', 'status': 'completed', 'reason': 'Limping on left hind leg',
        'result': 'Arthritis flare; started an anti-inflammatory.',
        'presenting_concern': 'Limping since a long walk two days ago.', 'assessment': 'Osteoarthritis flare.',
        'treatment': 'Carprofen; rest for one week.', 'follow_up': 'Recheck in one month.'}),
    'juniper_recheck': ('juniper', 'dana', 4, 10, {
        'entry_type': 'checkup', 'status': 'scheduled', 'reason': 'Arthritis recheck',
        'pre_visit_notes': 'Owner reports she is walking better.'}),
    'clementine_dental': ('clementine', 'marcus', -60, 8, {
        'entry_type': 'procedure', 'status': 'completed', 'reason': 'Dental cleaning',
        'result': 'Cleaned; one tooth extracted.', 'treatment': 'Extraction of one premolar.'}),
    'clementine_nails': ('clementine', 'marcus', -10, 16, {
        'entry_type': 'visit', 'status': 'cancelled', 'reason': 'Nail trim'}),
    'atlas_booster': ('atlas', 'priya', 2, 11, {
        'entry_type': 'checkup', 'status': 'scheduled', 'reason': 'Vaccination booster'}),
    'waffles_hay': ('waffles', 'priya', 0, 8, {
        'entry_type': 'visit', 'status': 'checked_in', 'reason': 'Not eating hay',
        'presenting_concern': 'Eating less hay for two days.'}),
}

DEMO_MEDICATIONS = [
    ('juniper', 'juniper_limp', -30, None, {
        'name': 'Carprofen 75 mg', 'directions': 'One tablet by mouth twice daily with food.', 'status': 'active'}),
    ('juniper', None, -400, -390, {
        'name': 'Amoxicillin 250 mg', 'directions': 'One capsule by mouth twice daily for ten days.',
        'status': 'inactive'}),
    ('clementine', 'clementine_dental', -60, -53, {
        'name': 'Buprenorphine oral', 'directions': '0.1 mL on the gums every 12 hours for pain.',
        'status': 'inactive'}),
    ('atlas', None, -200, None, {
        'name': 'Monthly heartworm preventive', 'directions': 'One chewable on the first of each month.',
        'status': 'active'}),
]


class Command(BaseCommand):
    help = 'Create demo accounts (one per role) and fictional pet records for local development.'

    def add_arguments(self, parser):
        parser.add_argument('--password', help='Password for new demo accounts. Asked for when left out.')

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('seed_demo is for local development and only runs with DEBUG on.')
        Account = get_user_model()
        usernames = [username for username, _ in DEMO_ACCOUNTS]
        password = None
        if Account.objects.filter(username__in=usernames).count() < len(usernames):
            password = options['password'] or self.ask_password()
            try:
                validate_password(password)
            except ValidationError as error:
                raise CommandError(' '.join(error.messages))

        accounts = {}
        for username, role in DEMO_ACCOUNTS:
            account = Account.objects.filter(username=username).first()
            created = account is None
            if created:
                account = Account.objects.create_user(username, password=password)
            profile, _ = Profile.objects.update_or_create(user=account, defaults={'role': role})
            if role in APPROVED_ROLES and profile.approved_at is None:
                profile.approved_at = timezone.now()
                profile.save()
            accounts[username] = account
            self.stdout.write(f"{'Created' if created else 'Kept'} {username} ({role})")

        for owner, name, notes in DEMO_RECORDS:
            if not User.objects.filter(user=accounts.get(owner), user_name=name).exists():
                User.objects.create(user=accounts.get(owner), user_name=name, additional_notes=notes)
        self.seed_clinical(clinician=accounts['demo_provider'], accounts=accounts)
        self.stdout.write(self.style.SUCCESS('Demo data is ready.'))

    def seed_clinical(self, clinician, accounts):
        """Fictional owners, pets, health entries, visits and medications, made through services.py.

        Each row is looked up by a stable key first and only created when missing, so a rerun adds nothing.
        """
        clinic = Clinic.objects.filter(name__iexact=DEMO_CLINIC['name']).first()
        if clinic is None:  # services.py has no clinic function yet
            clinic = Clinic(**DEMO_CLINIC)
            clinic.full_clean()
            clinic.save()

        owners = {}
        for key, values in DEMO_OWNERS.items():
            owners[key] = (Owner.objects.filter(phone=normalize_phone(values['phone'])).first()
                           or services.create_owner(actor=None, **values))
        for key, username in DEMO_OWNER_ACCOUNTS.items():
            owner, account = owners[key], accounts[username]
            # Only when the owner has no sign-in and the sign-in has no owner: a link someone changed is kept.
            if owner.user_id is None and not Owner.objects.filter(user=account).exists():
                owner.user = account
                owner.full_clean()
                owner.save(update_fields=['user', 'updated_at'])

        today = timezone.localdate()
        pets = {}
        for key, (owner_keys, age_days, values, health) in DEMO_PETS.items():
            pet = Pet.objects.filter(microchip_id=values['microchip_id']).first()
            if pet is None:
                pet = services.create_pet(primary_owner=owners[owner_keys[0]], actor=None,
                                          date_of_birth=today - timedelta(days=age_days), **values)
                for category, (state, names) in health.items():
                    services.set_health(pet, category, state, names, actor=None)
            for other in owner_keys[1:]:
                # Only when missing: link_owner refuses an owner archived since the first run.
                if not PetOwnership.objects.filter(pet=pet, owner=owners[other]).exists():
                    services.link_owner(pet, owners[other], actor=None)
            pets[key] = pet

        visits = {}
        for key, (pet_key, owner_key, days, hour, values) in DEMO_VISITS.items():
            pet = pets[pet_key]
            visit = Visit.objects.filter(pet=pet, reason=values['reason']).first()
            if visit is None:
                when = timezone.make_aware(datetime.combine(today + timedelta(days=days), time(hour)))
                visit = services.save_visit(
                    pet=pet, clinic=clinic, occurred_at=when, brought_in_by=owners.get(owner_key),
                    clinician=clinician if values.get('status') != 'scheduled' else None, actor=None, **values)
            visits[key] = visit

        for pet_key, visit_key, started, ended, values in DEMO_MEDICATIONS:
            pet = pets[pet_key]
            if not Medication.objects.filter(pet=pet, name=values['name']).exists():
                services.save_medication(
                    pet=pet, visit=visits.get(visit_key), actor=None,
                    started_on=today + timedelta(days=started) if started is not None else None,
                    ended_on=today + timedelta(days=ended) if ended is not None else None, **values)

    def ask_password(self):
        password = getpass.getpass('Password for the demo accounts: ')
        if password != getpass.getpass('Password again: '):
            raise CommandError('The passwords did not match.')
        return password
