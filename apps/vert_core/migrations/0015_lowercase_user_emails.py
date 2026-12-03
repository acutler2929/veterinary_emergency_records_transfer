# Data only: emails are stored in lower case.
# The reverse does nothing: the original capitals are not kept, so they cannot be restored.

from django.db import migrations


def check_duplicate_emails(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM auth_user WHERE email <> '' GROUP BY lower(email) HAVING COUNT(*) > 1"
        )
        if cursor.fetchone():
            raise RuntimeError(
                "Two or more accounts use the same nonblank email ignoring case. Review and resolve "
                "those accounts before VERT can apply the unique-email migration."
            )


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("vert_core", "0014_delete_medicalprovider"),
    ]

    operations = [
        migrations.RunPython(check_duplicate_emails, migrations.RunPython.noop),
        migrations.RunSQL(
            sql="UPDATE auth_user SET email = lower(email) WHERE email <> lower(email)",
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
