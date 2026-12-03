# Data only: emails are stored in lower case.
# The reverse does nothing: the original capitals are not kept, so they cannot be restored.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("vert_core", "0014_delete_medicalprovider"),
    ]

    operations = [
        migrations.RunSQL(
            sql="UPDATE auth_user SET email = lower(email) WHERE email <> lower(email)",
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
