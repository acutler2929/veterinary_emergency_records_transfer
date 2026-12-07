#!/usr/bin/env bash
# The official image calls this only when initializing the persistent data volume.
(
    set -eu
    set -a
    . /run/vert-owner/owner.env
    . /run/vert-app/app.env
    set +a

    psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --no-psqlrc -v ON_ERROR_STOP=1 <<'SQL'
\getenv owner_password DB_OWNER_PASSWORD
\getenv app_password DB_PASSWORD
BEGIN;
CREATE ROLE vert_owner LOGIN CREATEDB PASSWORD :'owner_password';
CREATE ROLE vert_app LOGIN PASSWORD :'app_password';
CREATE ROLE vert_readonly NOLOGIN;
ALTER ROLE vert_readonly SET default_transaction_read_only = on;
ALTER ROLE vert_app SET statement_timeout = '30s';
ALTER ROLE vert_app SET idle_in_transaction_session_timeout = '60s';
ALTER DATABASE vert OWNER TO vert_owner;
REVOKE ALL ON DATABASE vert FROM PUBLIC;
GRANT CONNECT ON DATABASE vert TO vert_owner, vert_app, vert_readonly;
GRANT USAGE ON SCHEMA public TO vert_app, vert_readonly;
ALTER DEFAULT PRIVILEGES FOR ROLE vert_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO vert_app;
ALTER DEFAULT PRIVILEGES FOR ROLE vert_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO vert_app;
ALTER DEFAULT PRIVILEGES FOR ROLE vert_owner IN SCHEMA public
    GRANT SELECT ON TABLES TO vert_readonly;
COMMIT;
SQL
)
