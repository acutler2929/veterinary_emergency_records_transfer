"""Set up VERT's PostgreSQL roles and database on this machine, and write the secrets files.
Run once per machine from the project folder, after installing requirements.txt:

    python scripts/db/bootstrap.py

It connects as the PostgreSQL superuser, creates the roles vert_owner, vert_app and
vert_readonly and the database vert if they are missing, applies their permissions and
timeouts, and writes two git-ignored files with generated secrets: .env (the app's settings)
and .env.owner (the owner role's login). It never prints a password. Running it again leaves
existing roles, the database and both files alone, and re-applies the permissions and timeouts.
It only sets up a local development database. See DATABASE.md.
"""
import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg import sql

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BASE_DIR / ".env"
OWNER_ENV_FILE = BASE_DIR / ".env.owner"
DB_NAME = "vert"
OWNER, APP, READONLY = "vert_owner", "vert_app", "vert_readonly"
ROLES = [OWNER, APP, READONLY]
DJANGO_DEFAULTS = [("client_encoding", "UTF8"), ("default_transaction_isolation", "read committed"), ("timezone", "UTC")]
ROLE_SETTINGS = {
    OWNER: DJANGO_DEFAULTS,
    APP: DJANGO_DEFAULTS + [("statement_timeout", "30s"), ("idle_in_transaction_session_timeout", "60s")],
    READONLY: [("default_transaction_read_only", "on"), ("statement_timeout", "60s")],
}
STARTING_OVER = "Nothing was changed. See 'Starting over' in DATABASE.md."

def is_local_host(host):
    # Same rule as vert/settings.py.
    return host in ("localhost", "127.0.0.1", "::1") or host.startswith("/")

def parse_args():
    parser = argparse.ArgumentParser(description="Create VERT's local PostgreSQL roles, database and secrets files.")
    parser.add_argument("--host", help="Local PostgreSQL host or socket folder. Default: the local socket, then localhost.")
    parser.add_argument("--port", default="5432", help="PostgreSQL port. Default: 5432.")
    parser.add_argument("--superuser", default="postgres" if os.name == "nt" else getpass.getuser(), help="PostgreSQL superuser name. Default: postgres on Windows, else your login name.")
    return parser.parse_args()

def connect(args, dbname):
    """Connect as the superuser. Asks for a password only if the server wants one."""
    hosts = [args.host] if args.host else ([None, "localhost"] if os.name != "nt" else ["localhost"])
    error = None
    for host in hosts:
        try:
            return psycopg.connect(host=host, port=args.port, user=args.superuser, password=args.password, dbname=dbname, autocommit=True)
        except psycopg.OperationalError as exc:
            error = exc
            if "password" in str(exc).lower() and args.password is None:
                args.password = getpass.getpass(f"PostgreSQL password for {args.superuser}: ")
                return connect(args, dbname)
    sys.exit(f"Could not connect to PostgreSQL as {args.superuser}: {error}")

def check_existing_state(conn):
    """Stop, changing nothing, if existing roles or the database differ from the design."""
    problems = []
    for name, superuser, createrole, replication, bypassrls, createdb in conn.execute(
            "SELECT rolname, rolsuper, rolcreaterole, rolreplication, rolbypassrls, rolcreatedb"
            " FROM pg_roles WHERE rolname = ANY(%s) ORDER BY rolname", [ROLES]):
        for attribute, present in [("SUPERUSER", superuser), ("CREATEROLE", createrole), ("REPLICATION", replication), ("BYPASSRLS", bypassrls), ("CREATEDB", createdb and name != OWNER)]:
            if present:
                problems.append(f"Role {name} has {attribute}, which the design does not allow." f" Fix: ALTER ROLE {name} NO{attribute};")
    for member, group in conn.execute(
            "SELECT m.rolname, g.rolname FROM pg_auth_members a JOIN pg_roles m ON m.oid = a.member"
            " JOIN pg_roles g ON g.oid = a.roleid WHERE m.rolname = ANY(%s) ORDER BY 1, 2", [ROLES]):
        problems.append(f"Role {member} is a member of role {group}, which the design does not allow." f" Fix: REVOKE {group} FROM {member};")
    row = conn.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s", [DB_NAME]).fetchone()
    if row and row[0] != OWNER:
        problems.append(f"Database {DB_NAME} is owned by {row[0]}, not {OWNER}.")
    if problems:
        sys.exit("\n".join(problems + [STARTING_OVER]))

def check_secret_files(existing):
    """A role whose password file is gone can't be used: its password is unknown."""
    for path, role in [(ENV_FILE, APP), (OWNER_ENV_FILE, OWNER)]:
        if role in existing and not path.exists():
            sys.exit(f"Role {role} already exists but {path.name} is missing, so its password is unknown.\n" + STARTING_OVER)
        if path.exists() and os.name == "posix" and path.stat().st_mode & 0o077:
            print(f"Warning: other users on this computer can read {path.name}. Fix: chmod 600 {path.name}")

def write_secret_file(path, values):
    text = "# Written by scripts/db/bootstrap.py. Never commit this file.\n"
    text += "".join(f"{key}={value}\n" for key, value in values.items())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)

def write_missing_secret_files(args, created):
    if ENV_FILE.exists():
        print(".env: already exists, left alone.")
    else:
        write_secret_file(ENV_FILE, {
            "SECRET_KEY": secrets.token_urlsafe(50),
            "DEBUG": "True",
            "ALLOWED_HOSTS": "",
            "DB_NAME": DB_NAME,
            "DB_USER": APP,
            "DB_PASSWORD": secrets.token_urlsafe(32),
            "DB_HOST": args.host or "localhost",
            "DB_PORT": args.port,
            "DB_SSLMODE": "prefer",
            "DB_CONN_MAX_AGE": "0",
        })
        created.append(".env")
        print(".env: written with a new app password and SECRET_KEY (not shown).")
    if OWNER_ENV_FILE.exists():
        print(".env.owner: already exists, left alone.")
    else:
        write_secret_file(OWNER_ENV_FILE, {"DB_OWNER_USER": OWNER, "DB_OWNER_PASSWORD": secrets.token_urlsafe(32)})
        created.append(".env.owner")
        print(".env.owner: written with a new owner password (not shown).")

def create_role(conn, role, password, extra):
    """Create a login role. The password is hashed here, so only its SCRAM hash reaches the server."""
    query = sql.SQL("CREATE ROLE {} LOGIN " + extra).format(sql.Identifier(role))
    if password:
        verifier = conn.pgconn.encrypt_password(password.encode(), role.encode(), b"scram-sha-256")
        query += sql.SQL(" PASSWORD {}").format(sql.Literal(verifier.decode()))
    conn.execute(query)

def main():
    args = parse_args()
    args.password = None
    if args.host and not is_local_host(args.host):
        sys.exit(f"--host {args.host} is not this computer. bootstrap.py only sets up a local development " "database (localhost, 127.0.0.1, ::1 or a socket folder). Nothing was changed.")
    created = []

    with connect(args, "postgres") as conn:
        existing = {row[0] for row in conn.execute("SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", [ROLES])}
        check_existing_state(conn)
        check_secret_files(existing)
        write_missing_secret_files(args, created)
        passwords = {OWNER: dotenv_values(OWNER_ENV_FILE).get("DB_OWNER_PASSWORD"), APP: dotenv_values(ENV_FILE).get("DB_PASSWORD"), READONLY: None}

        for role, extra in [(OWNER, "CREATEDB NOSUPERUSER NOCREATEROLE"), (APP, "NOCREATEDB NOSUPERUSER NOCREATEROLE"), (READONLY, "NOCREATEDB NOSUPERUSER NOCREATEROLE")]:
            if role in existing:
                print(f"Role {role}: already exists, left alone.")
                continue
            if role != READONLY and not passwords[role]:
                sys.exit(f"Role {role} is missing and its secrets file has no password for it. Nothing more was changed.")
            create_role(conn, role, passwords[role], extra)
            created.append(role)
            print(f"Role {role}: created.")

        if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [DB_NAME]).fetchone():
            print(f"Database {DB_NAME}: already exists, left alone.")
        else:
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(DB_NAME), sql.Identifier(OWNER)))
            created.append(DB_NAME)
            print(f"Database {DB_NAME}: created (owner {OWNER}, UTF8).")
        for role, role_settings in ROLE_SETTINGS.items():
            for name, value in role_settings:
                conn.execute(sql.SQL("ALTER ROLE {} SET {} = {}").format(sql.Identifier(role), sql.Identifier(name), sql.Literal(value)))

    db, owner, app, readonly = (sql.Identifier(name) for name in (DB_NAME, OWNER, APP, READONLY))
    with connect(args, DB_NAME) as conn:
        for statement in [
            # ALL, not only CONNECT: also takes away TEMPORARY (creating temporary tables).
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(db),
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}, {}").format(db, owner, app, readonly),
            sql.SQL("GRANT USAGE ON SCHEMA public TO {}, {}").format(app, readonly),
            sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public"
                    " GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}").format(owner, app),
            sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public"
                    " GRANT USAGE, SELECT ON SEQUENCES TO {}").format(owner, app),
            sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public"
                    " GRANT SELECT ON TABLES TO {}").format(owner, readonly),
        ]:
            conn.execute(statement)
    print("Permissions and role timeouts applied (unchanged where already in place).")

    if created:
        print("Created: " + ", ".join(created) + ".")
    else:
        print("Everything already existed. Nothing was created.")
    if READONLY in created:
        print(f"{READONLY} has no password yet. Set one yourself: psql -d postgres -c '\\password {READONLY}'")
    print("Next: python manage.py migrate --settings=vert.settings_owner, then db_grants (see DATABASE.md).")

if __name__ == "__main__":
    main()
