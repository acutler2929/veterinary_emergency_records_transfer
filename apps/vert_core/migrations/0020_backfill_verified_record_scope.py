import re
from collections import defaultdict

from django.db import migrations

from ..migration_compat import has_jakes_test_checkpoint


def map_legacy_contacts(apps, db):
    legacy = apps.get_model("vert_core", "PetOwner").objects.using(db)
    owners = apps.get_model("vert_core", "Owner").objects.using(db)
    for contact in legacy.exclude(user_id=None).select_related("user").iterator():
        account = contact.user
        first_name = account.first_name.strip()
        last_name = account.last_name.strip()
        if not first_name or not last_name or max(len(first_name), len(last_name)) > 100:
            continue
        phone = contact.emergency_contact_phone.strip()
        owners.get_or_create(
            user_id=account.pk,
            defaults={
                "first_name": first_name,
                "last_name": last_name,
                "email": account.email.strip().lower(),
                "address": contact.home_address,
                "emergency_contact_name": contact.emergency_contact_name,
                "emergency_contact_phone": phone if re.fullmatch(r"\+[1-9][0-9]{7,14}", phone) else "",
            },
        )


def set_unambiguous_scope(apps, schema_editor):
    connection = schema_editor.connection
    if has_jakes_test_checkpoint(connection):
        # Existing explicit and unassigned clinic values already reflect this workflow.
        return

    db = connection.alias
    map_legacy_contacts(apps, db)
    clinics = apps.get_model("vert_core", "Clinic").objects.using(db)
    owners = apps.get_model("vert_core", "Owner").objects.using(db)
    pets = apps.get_model("vert_core", "Pet").objects.using(db)
    visits = apps.get_model("vert_core", "Visit").objects.using(db)
    ownerships = apps.get_model("vert_core", "PetOwnership").objects.using(db)

    live_clinics = set(clinics.filter(archived_at__isnull=True).values_list("pk", flat=True))
    pet_scopes = defaultdict(set)
    for pet_id, clinic_id in visits.filter(
        archived_at__isnull=True, pet__archived_at__isnull=True,
    ).values_list("pet_id", "clinic_id").distinct().iterator():
        pet_scopes[pet_id].add(clinic_id)
    for pet_id, choices in pet_scopes.items():
        if len(choices) == 1 and (clinic_id := next(iter(choices))) in live_clinics:
            pets.filter(pk=pet_id, clinic__isnull=True).update(clinic_id=clinic_id)

    owner_scopes = defaultdict(set)
    for owner_id, clinic_id in ownerships.filter(
        archived_at__isnull=True, pet__archived_at__isnull=True,
    ).values_list("owner_id", "pet__clinic_id").distinct().iterator():
        owner_scopes[owner_id].add(clinic_id)
    for owner_id, choices in owner_scopes.items():
        if len(choices) == 1 and (clinic_id := next(iter(choices))) in live_clinics:
            owners.filter(pk=owner_id, clinic__isnull=True).update(clinic_id=clinic_id)


class Migration(migrations.Migration):
    dependencies = [("vert_core", "0019_frontend_record_extensions")]

    operations = [migrations.RunPython(set_unambiguous_scope, migrations.RunPython.noop)]
