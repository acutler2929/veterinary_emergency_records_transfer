# Data only: old role text to the new values. Vets and admins count as approved.

from django.db import migrations
from django.db.models import Q
from django.utils import timezone


def convert_roles(apps, schema_editor):
    Profile = apps.get_model("vert_core", "Profile")
    now = timezone.now()  # update() skips auto_now, so updated_at is set here
    Profile.objects.filter(role="medical provider", approved_at__isnull=True).update(approved_at=now, updated_at=now)
    Profile.objects.filter(role="admin", approved_at__isnull=True).update(approved_at=now, updated_at=now)
    Profile.objects.filter(role="medical provider").update(role="veterinarian", updated_at=now)
    Profile.objects.filter(role="pet owner").update(role="pet_owner", updated_at=now)


def restore_roles(apps, schema_editor):
    # Role text only: approval columns stay as they are (0011's reverse drops them).
    Profile = apps.get_model("vert_core", "Profile")
    blocked = Profile.objects.filter(Q(role="clinic_staff") | Q(role="veterinarian", approved_at__isnull=True)).count()
    if blocked:
        raise RuntimeError(
            f"Cannot reverse 0012: {blocked} profile(s) are clinic staff or veterinarians without approval. "
            "The old role values cannot represent them, so reversing would turn them into approved "
            "medical providers. Change those profiles first, then reverse again."
        )
    Profile.objects.filter(role="veterinarian").update(role="medical provider")
    Profile.objects.filter(role="pet_owner").update(role="pet owner")


class Migration(migrations.Migration):
    dependencies = [
        ("vert_core", "0011_clinic_and_profile_columns"),
    ]

    operations = [
        migrations.RunPython(convert_roles, restore_roles),
    ]
