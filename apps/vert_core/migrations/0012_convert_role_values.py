# Normalize legacy role text without granting record access.

from django.db import migrations
from django.utils import timezone

from ..migration_compat import has_jakes_test_checkpoint


def convert_roles(apps, schema_editor):
    # This checkpoint already mapped roles and intentionally kept unapproved accounts pending.
    if has_jakes_test_checkpoint(schema_editor.connection):
        return
    profiles = apps.get_model("vert_core", "Profile").objects.using(schema_editor.connection.alias)
    now = timezone.now()  # update() skips auto_now, so updated_at is set here
    profiles.filter(role="medical provider").update(role="veterinarian", updated_at=now)
    profiles.filter(role="pet owner").update(role="pet_owner", updated_at=now)


def restore_roles(apps, schema_editor):
    # Role text only: approval columns stay as they are (0011's reverse drops them).
    profiles = apps.get_model("vert_core", "Profile").objects.using(schema_editor.connection.alias)
    if profiles.filter(role="clinic_staff").exists():
        raise RuntimeError("Cannot reverse 0012 while profiles still use the clinic staff role.")
    profiles.filter(role="veterinarian").update(role="medical provider")
    profiles.filter(role="pet_owner").update(role="pet owner")


class Migration(migrations.Migration):
    dependencies = [
        ("vert_core", "0011_clinic_and_profile_columns"),
    ]

    operations = [
        migrations.RunPython(convert_roles, restore_roles),
    ]
