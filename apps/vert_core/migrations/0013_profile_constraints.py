# Profile rules, added after 0012 has converted every existing role.

from django.db import migrations, models

from ..migration_compat import ReuseVerifiedCheckpoint


class Migration(migrations.Migration):
    dependencies = [
        ("vert_core", "0012_convert_role_values"),
    ]

    canonical_operations = [
        migrations.AddConstraint(
            model_name="profile",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("role__in", ["admin", "veterinarian", "clinic_staff", "pet_owner"]),
                    ("role", ""),
                    _connector="OR",
                ),
                name="ck_profile_role",
            ),
        ),
        migrations.AddConstraint(
            model_name="profile",
            constraint=models.CheckConstraint(
                condition=models.Q(("approved_by__isnull", True), ("approved_at__isnull", False), _connector="OR"),
                name="ck_profile_approver_needs_time",
            ),
        ),
    ]

    operations = [ReuseVerifiedCheckpoint(canonical_operations, ('Profile',))]
