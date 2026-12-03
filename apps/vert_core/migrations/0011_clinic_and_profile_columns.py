# Structure only. Data changes are in 0012, the profile rules in 0013.

import django.db.models.deletion
import django.db.models.functions.text
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

from ..migration_compat import ReuseVerifiedCheckpoint


class Migration(migrations.Migration):
    dependencies = [
        ("vert_core", "0010_remove_user_user_permissions"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    canonical_operations = [
        migrations.CreateModel(
            name="Clinic",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("archived_at", models.DateTimeField(blank=True, null=True)),
                ("name", models.CharField(max_length=150)),
                ("address", models.TextField(blank=True, db_default="", default="")),
                ("phone", models.CharField(blank=True, db_default="", default="", max_length=20)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "vert_core_clinic",
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("name__regex", "\\S")), name="ck_clinic_name_not_blank"),
                    models.UniqueConstraint(django.db.models.functions.text.Lower("name"), name="uq_clinic_name_lower"),
                    models.CheckConstraint(
                        condition=models.Q(("phone", ""), ("phone__regex", "^\\+[1-9][0-9]{7,14}$"), _connector="OR"),
                        name="ck_clinic_phone_e164",
                    ),
                ],
            },
        ),
        # Existing profile rows get the migration time; new rows get it from auto_now_add.
        migrations.AddField(
            model_name="profile",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="profile",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddField(
            model_name="profile",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="profile",
            name="updated_by",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="profile",
            name="clinic",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="vert_core.clinic",
            ),
        ),
        migrations.AddField(
            model_name="profile",
            name="approved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="profile",
            name="approved_by",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="profile",
            name="role",
            field=models.CharField(
                blank=True,
                choices=[
                    ("admin", "Admin"),
                    ("veterinarian", "Veterinarian"),
                    ("clinic_staff", "Clinic staff"),
                    ("pet_owner", "Pet owner"),
                ],
                db_default="",
                default="",
                max_length=20,
            ),
        ),
    ]

    operations = [ReuseVerifiedCheckpoint(canonical_operations, ('Clinic', 'Profile'))]
