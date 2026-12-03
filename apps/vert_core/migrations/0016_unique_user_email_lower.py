# Staff emails are unique ignoring case; blank emails are allowed many times.
# Fails loudly if auth_user still holds two emails that differ only by case.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("vert_core", "0015_lowercase_user_emails"),
    ]

    operations = [
        migrations.RunSQL(
            sql="CREATE UNIQUE INDEX uq_auth_user_email_lower ON auth_user (lower(email)) WHERE email <> ''",
            reverse_sql="DROP INDEX uq_auth_user_email_lower",
        ),
    ]
