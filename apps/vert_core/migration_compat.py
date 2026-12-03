"""Apply canonical state to a verified predecessor schema without replaying its DDL."""

from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError
from django.db.migrations.recorder import MigrationRecorder


JAKES_TEST_CHECKPOINT = {
    ("vert_core", "0011_integrated_records"),
    ("vert_core", "0012_migrate_legacy_access"),
}


def has_jakes_test_checkpoint(connection):
    applied = JAKES_TEST_CHECKPOINT.intersection(MigrationRecorder(connection).applied_migrations())
    if applied and applied != JAKES_TEST_CHECKPOINT:
        raise RuntimeError(
            "The previous JakesTest migrations are only partly applied. Restore a complete backup "
            "or finish the original migrations using the previous JakesTest revision."
        )
    return bool(applied)


def normalize_sql_type(value):
    value = value.lower().replace("character varying", "varchar")
    return "".join(value.split())


def table_field_types(connection, cursor, table):
    if connection.vendor != "postgresql":
        return {
            column.name: normalize_sql_type(str(column.type_code))
            for column in connection.introspection.get_table_description(cursor, table)
        }
    cursor.execute(
        "SELECT attname, pg_catalog.format_type(atttypid, atttypmod) "
        "FROM pg_catalog.pg_attribute "
        "WHERE attrelid = to_regclass(%s) AND attnum > 0 AND NOT attisdropped",
        [table],
    )
    return {name: normalize_sql_type(sql_type) for name, sql_type in cursor.fetchall()}


def require_checkpoint_schema(connection, apps, model_names):
    issues = []
    introspection = connection.introspection
    with connection.cursor() as cursor:
        tables = set(introspection.table_names(cursor))
        for model_name in model_names:
            model = apps.get_model("vert_core", model_name)
            table = model._meta.db_table
            if table not in tables:
                issues.append(f"{table} is missing")
                continue

            columns = {column.name: column for column in introspection.get_table_description(cursor, table)}
            types = table_field_types(connection, cursor, table)
            constraints = introspection.get_constraints(cursor, table)
            for field in model._meta.local_fields:
                column = columns.get(field.column)
                if column is None:
                    issues.append(f"{table}.{field.column} is missing")
                    continue
                expected_sql_type = normalize_sql_type(field.db_type(connection))
                if types[field.column] != expected_sql_type:
                    issues.append(f"{table}.{field.column} has a different data type")
                # The old integrated Pet schema already allowed dates of birth to be unknown.
                expected_nullable = field.null or (model_name == "Pet" and field.name == "date_of_birth")
                if column.null_ok != expected_nullable and not field.primary_key:
                    issues.append(f"{table}.{field.column} has different nullability")
                if field.is_relation and field.db_constraint:
                    target = (field.related_model._meta.db_table, field.target_field.column)
                    if not any(
                        item["foreign_key"] == target and item["columns"] == [field.column]
                        for item in constraints.values()
                    ):
                        issues.append(f"{table}.{field.column} is missing its foreign key")
                if field.unique and not any(
                    item["unique"] and item["columns"] == [field.column] or
                    item["primary_key"] and item["columns"] == [field.column]
                    for item in constraints.values()
                ):
                    issues.append(f"{table}.{field.column} is missing its unique key")

            for constraint in model._meta.constraints:
                kind = "check" if isinstance(constraint, models.CheckConstraint) else "unique"
                if not constraints.get(constraint.name, {}).get(kind):
                    issues.append(f"{table} is missing {constraint.name}")
            for index in model._meta.indexes:
                if not constraints.get(index.name, {}).get("index"):
                    issues.append(f"{table} is missing {index.name}")

    if issues:
        raise RuntimeError("The previous JakesTest database does not match its checkpoint: " + "; ".join(issues))


class ReuseVerifiedCheckpoint(migrations.SeparateDatabaseAndState):
    def __init__(self, operations, model_names):
        super().__init__(database_operations=operations, state_operations=operations)
        self.model_names = model_names

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if has_jakes_test_checkpoint(schema_editor.connection):
            require_checkpoint_schema(schema_editor.connection, to_state.apps, self.model_names)
        else:
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if has_jakes_test_checkpoint(schema_editor.connection):
            raise IrreversibleError("Restore the previous JakesTest backup to downgrade this merged database.")
        super().database_backwards(app_label, schema_editor, from_state, to_state)
