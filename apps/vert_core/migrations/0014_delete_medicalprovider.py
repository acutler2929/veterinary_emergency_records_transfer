# Retire the unused MedicalProvider model.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("vert_core", "0013_profile_constraints"),
    ]

    operations = [
        migrations.DeleteModel(
            name="MedicalProvider",
        ),
    ]
