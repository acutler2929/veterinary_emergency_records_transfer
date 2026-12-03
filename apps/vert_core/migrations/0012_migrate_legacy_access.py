import re

from django.db import migrations, models


LEGACY_ROLES = {"medical provider": "clinic_staff", "pet owner": "pet_owner"}
CURRENT_ROLES = ["admin", "veterinarian", "clinic_staff", "pet_owner"]


def migrate_roles_and_owners(apps, schema_editor):
    db = schema_editor.connection.alias
    profiles = apps.get_model("vert_core", "Profile").objects.using(db)
    for legacy_role, role in LEGACY_ROLES.items():
        profiles.filter(role=legacy_role).update(role=role)
    profiles.exclude(role__in=CURRENT_ROLES).update(role="")

    # Legacy contacts carry no clinic approval. Keep the source rows for manual review.
    legacy_owners = apps.get_model("vert_core", "PetOwner").objects.using(db)
    owners = apps.get_model("vert_core", "Owner").objects.using(db)
    for contact in legacy_owners.exclude(user_id=None).select_related("user").iterator():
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


def restore_legacy_roles(apps, schema_editor):
    profiles = apps.get_model("vert_core", "Profile").objects.using(schema_editor.connection.alias)
    profiles.filter(role__in=("veterinarian", "clinic_staff")).update(role="medical provider")
    profiles.filter(role="pet_owner").update(role="pet owner")


class Migration(migrations.Migration):
    # PostgreSQL must commit legacy data writes before the table constraint is installed.
    atomic = False
    dependencies = [("vert_core", "0011_integrated_records")]

    operations = [
        migrations.RunPython(migrate_roles_and_owners, restore_legacy_roles, atomic=True),
        migrations.AddConstraint(
            model_name="profile",
            constraint=models.CheckConstraint(
                condition=models.Q(role__in=CURRENT_ROLES) | models.Q(role=""),
                name="ck_profile_role",
            ),
        ),
    ]
