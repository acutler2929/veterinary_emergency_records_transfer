import getpass
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.vert_core.models import Clinic, Owner, Pet, PetOwnership, Profile, Visit

DEMO_ACCOUNTS = {
    "demo_provider": (Profile.Role.VETERINARIAN, "Morgan", "Demo"),
    "demo_staff": (Profile.Role.CLINIC_STAFF, "Robin", "Demo"),
    "demo_admin": (Profile.Role.ADMIN, "Avery", "Demo"),
    "demo_owner": (Profile.Role.PET_OWNER, "Jamie", "Demo"),
    "demo_owner2": (Profile.Role.PET_OWNER, "Casey", "Demo"),
}

DEMO_PETS = [
    ("demo_owner", "Biscuit", Pet.Species.DOG),
    ("demo_owner", "Pepper", Pet.Species.CAT),
    ("demo_owner2", "Mango", Pet.Species.CAT),
]


class Command(BaseCommand):
    help = "Create fictional accounts and pet records for an isolated local development database."

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Password for new demo accounts. Prompted if omitted.")

    @transaction.atomic
    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        local_hosts = ("", "localhost", "127.0.0.1", "::1")
        if not settings.DEBUG or database.get("HOST", "") not in local_hosts:
            raise CommandError("Use a local database with DEBUG enabled for fictional demo data.")

        account_model = get_user_model()
        existing = {account.username: account for account in account_model.objects.filter(username__in=DEMO_ACCOUNTS)}
        password = None
        if len(existing) < len(DEMO_ACCOUNTS):
            password = options["password"] or self.ask_password()
            try:
                validate_password(password)
            except ValidationError as error:
                raise CommandError(" ".join(error.messages)) from error

        now = timezone.now()
        clinic, _ = Clinic.objects.get_or_create(name="VERT demo clinic")
        if clinic.archived_at:
            raise CommandError("The demo clinic is archived.")

        accounts = {}
        for username, (role, first_name, last_name) in DEMO_ACCOUNTS.items():
            email = f"{username}@example.test"
            account = existing.get(username)
            if account is None:
                account = account_model.objects.create_user(
                    username, password=password, email=email, first_name=first_name, last_name=last_name,
                )
            elif account.email != email:
                raise CommandError(f"{username} already belongs to a non-demo account.")

            provider_clinic = clinic if role in (Profile.Role.VETERINARIAN, Profile.Role.CLINIC_STAFF) else None
            profile, _ = Profile.objects.get_or_create(user=account)
            if profile.role != role or profile.clinic_id != getattr(provider_clinic, "pk", None) or not profile.approved_at:
                profile.role = role
                profile.clinic = provider_clinic
                profile.approved_at = now
                profile.save()
            accounts[username] = account
            self.stdout.write(f"{username} ({role})")

        for username, name, species in DEMO_PETS:
            account = accounts[username]
            owner, _ = Owner.objects.get_or_create(
                user=account,
                defaults={"first_name": account.first_name, "last_name": account.last_name, "clinic": clinic},
            )
            pet, _ = Pet.objects.get_or_create(
                name=name, clinic=clinic,
                defaults={
                    "species": species,
                    "date_of_birth": date(2020, 5, 15),
                    "is_birth_date_estimated": True,
                    "notes": "Fictional demo pet.",
                },
            )
            PetOwnership.objects.get_or_create(pet=pet, owner=owner, defaults={"is_primary": True})
            Visit.objects.get_or_create(
                pet=pet,
                clinic=clinic,
                reason="Demo wellness check",
                defaults={
                    "clinician": accounts["demo_provider"],
                    "occurred_at": now + timedelta(days=7),
                    "entry_type": Visit.EntryType.CHECKUP,
                },
            )
        self.stdout.write(self.style.SUCCESS("Fictional demo data is ready."))

    def ask_password(self):
        password = getpass.getpass("Password for the demo accounts: ")
        if password != getpass.getpass("Password again: "):
            raise CommandError("The passwords did not match.")
        return password
