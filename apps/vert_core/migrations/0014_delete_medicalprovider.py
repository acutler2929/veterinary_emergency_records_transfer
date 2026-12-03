# Retire the unused model while preserving any historical provider details.

from django.core.management.color import no_style
from django.db import migrations


def archive_table(connection):
    if connection.vendor == "postgresql":
        return '"vert_archive"."medical_provider"'
    return '"vert_archive_medical_provider"'


def archive_provider_details(apps, schema_editor):
    Provider = apps.get_model("vert_core", "MedicalProvider")
    if not Provider.objects.using(schema_editor.connection.alias).exists():
        return
    if schema_editor.connection.vendor == "postgresql":
        # The private schema is owned by the database owner, outside public's role grants.
        schema_editor.execute('CREATE SCHEMA IF NOT EXISTS "vert_archive"')
    table = schema_editor.quote_name(Provider._meta.db_table)
    schema_editor.execute(f"CREATE TABLE {archive_table(schema_editor.connection)} AS SELECT * FROM {table}")


def restore_provider_details(apps, schema_editor):
    connection = schema_editor.connection
    Provider = apps.get_model("vert_core", "MedicalProvider")
    archive = archive_table(connection)
    with connection.cursor() as cursor:
        if connection.vendor == "postgresql":
            cursor.execute("SELECT to_regclass(%s) IS NOT NULL", [archive])
            exists = cursor.fetchone()[0]
        else:
            exists = "vert_archive_medical_provider" in connection.introspection.table_names(cursor)
    if not exists:
        return

    target = schema_editor.quote_name(Provider._meta.db_table)
    columns = ", ".join(schema_editor.quote_name(field.column) for field in Provider._meta.local_fields)
    schema_editor.execute(f"INSERT INTO {target} ({columns}) SELECT {columns} FROM {archive}")
    for statement in connection.ops.sequence_reset_sql(no_style(), [Provider]):
        schema_editor.execute(statement)
    schema_editor.execute(f"DROP TABLE {archive}")


class Migration(migrations.Migration):
    dependencies = [
        ("vert_core", "0013_profile_constraints"),
    ]

    operations = [
        migrations.RunPython(archive_provider_details, restore_provider_details),
        migrations.DeleteModel(name="MedicalProvider"),
    ]
