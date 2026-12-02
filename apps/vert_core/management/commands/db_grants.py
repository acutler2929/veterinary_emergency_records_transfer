from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from psycopg import sql

APP_ROLE = "vert_app"
READONLY_ROLE = "vert_readonly"

RECORD_TABLES = [
    "vert_core_clinic",
    "vert_core_owner",
    "vert_core_pet",
    "vert_core_pet_ownership",
    "vert_core_health_entry",
    "vert_core_visit",
    "vert_core_medication",
]

APP_READ_ONLY_TABLES = ["django_migrations"]
READONLY_HIDDEN_TABLES = ["django_session", "account_emailconfirmation"]
USER_TABLE, HIDDEN_COLUMN = "auth_user", "password"

class Command(BaseCommand):
    help = (f"Limit {APP_ROLE} and {READONLY_ROLE} on the tables listed in this command, then check the " "limits hold. Run after any migration, with --settings=vert.settings_owner.")

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            self.cursor = cursor
            self.refuse_unless_owner()
            # Each entry: (role, table, column or None, privilege, message printed once verified).
            expected = []

            for table in self.existing(RECORD_TABLES):
                self.run("REVOKE DELETE ON {} FROM {}", table, APP_ROLE)
                expected.append((APP_ROLE, table, None, "DELETE", f"Revoked DELETE from {APP_ROLE} on {table}"))

            for table in self.existing(APP_READ_ONLY_TABLES):
                self.run("REVOKE INSERT, UPDATE, DELETE ON {} FROM {}", table, APP_ROLE)
                expected += [(APP_ROLE, table, None, "INSERT", None), (APP_ROLE, table, None, "UPDATE", None), (APP_ROLE, table, None, "DELETE", f"Revoked INSERT, UPDATE, DELETE on {table} from {APP_ROLE}")]

            for table in self.existing(READONLY_HIDDEN_TABLES):
                self.run("REVOKE SELECT ON {} FROM {}", table, READONLY_ROLE)
                expected.append((READONLY_ROLE, table, None, "SELECT", f"Revoked SELECT on {table} from {READONLY_ROLE}"))

            for table in self.existing([USER_TABLE]):
                columns = self.columns_except(table, HIDDEN_COLUMN)
                self.run("REVOKE SELECT ON {} FROM {}", table, READONLY_ROLE)
                self.cursor.execute(sql.SQL("GRANT SELECT ({}) ON {} TO {}").format(sql.SQL(", ").join(sql.Identifier(column) for column in columns), sql.Identifier(table), sql.Identifier(READONLY_ROLE)))
                expected.append((READONLY_ROLE, table, HIDDEN_COLUMN, "SELECT", f"{READONLY_ROLE} can read every {table} column except {HIDDEN_COLUMN}"))
                self.check_columns_readable(table, columns)
            self.verify(expected)

    def refuse_unless_owner(self):
        self.cursor.execute("SELECT current_user, pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()")
        user, owner = self.cursor.fetchone()
        if user != owner:
            raise CommandError(f"Connected as {user}, but db_grants must run as the database owner ({owner}). " "Use --settings=vert.settings_owner.")

    def existing(self, tables):
        found = []
        for table in tables:
            self.cursor.execute("SELECT to_regclass(%s) IS NOT NULL", [table])
            if self.cursor.fetchone()[0]:
                found.append(table)
            else:
                self.stdout.write(f"Skipped {table} (table does not exist yet)")
        return found

    def run(self, template, table, role):
        self.cursor.execute(sql.SQL(template).format(sql.Identifier(table), sql.Identifier(role)))

    def columns_except(self, table, hidden):
        self.cursor.execute("SELECT attname FROM pg_attribute WHERE attrelid = to_regclass(%s) AND attnum > 0" " AND NOT attisdropped AND attname <> %s ORDER BY attnum", [table, hidden])
        return [row[0] for row in self.cursor.fetchall()]

    def check_columns_readable(self, table, columns):
        for column in columns:
            self.cursor.execute("SELECT has_column_privilege(%s, %s, %s, 'SELECT')", [READONLY_ROLE, table, column])
            if not self.cursor.fetchone()[0]:
                raise CommandError(f"Check failed: {READONLY_ROLE} cannot SELECT {table}.{column} after the grant.")

    def verify(self, expected):
        """Check each privilege is really gone, whether held directly, through PUBLIC or another role."""
        for role, table, column, privilege, _ in expected:
            if column:
                query, params = "SELECT has_column_privilege(%s, %s, %s, %s)", [role, table, column, privilege]
            elif privilege == "DELETE":
                query, params = "SELECT has_table_privilege(%s, %s, %s)", [role, table, privilege]
            else:  # also catches the privilege granted on single columns
                query, params = "SELECT has_any_column_privilege(%s, %s, %s)", [role, table, privilege]
            self.cursor.execute(query, params)
            if self.cursor.fetchone()[0]:
                target = f"{table}.{column}" if column else table
                raise CommandError(f"Check failed: {role} still has {privilege} on {target}, through a direct grant, " "PUBLIC or another role. Remove that grant and run db_grants again.")
        for *_, message in expected:
            if message:
                self.stdout.write(message)