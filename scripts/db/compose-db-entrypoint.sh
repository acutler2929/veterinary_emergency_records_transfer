#!/usr/bin/env bash
set -euo pipefail
umask 077

random_secret() {
    od -An -N32 -tx1 /dev/urandom | tr -d ' \n'
}

owner_env=/run/vert-owner/owner.env
app_env=/run/vert-app/app.env
if [ -s "$PGDATA/PG_VERSION" ]; then
    for path in "$POSTGRES_PASSWORD_FILE" "$owner_env" "$app_env"; do
        if [ ! -s "$path" ]; then
            echo "Restore the missing VERT credential volume before using the existing database." >&2
            exit 1
        fi
    done
fi

# Keep credentials stable across restarts and out of the source tree.
if [ ! -s "$POSTGRES_PASSWORD_FILE" ]; then
    printf '%s\n' "$(random_secret)" > "$POSTGRES_PASSWORD_FILE.tmp"
    chown postgres:postgres "$POSTGRES_PASSWORD_FILE.tmp"
    mv "$POSTGRES_PASSWORD_FILE.tmp" "$POSTGRES_PASSWORD_FILE"
fi
if [ ! -s "$owner_env" ]; then
    printf 'DB_OWNER_USER=vert_owner\nDB_OWNER_PASSWORD=%s\n' "$(random_secret)" > "$owner_env.tmp"
    chmod 444 "$owner_env.tmp"
    mv "$owner_env.tmp" "$owner_env"
fi
if [ ! -s "$app_env" ]; then
    printf 'DB_NAME=vert\nDB_USER=vert_app\nDB_PASSWORD=%s\nSECRET_KEY=%s\n' \
        "$(random_secret)" "$(random_secret)" > "$app_env.tmp"
    chmod 444 "$app_env.tmp"
    mv "$app_env.tmp" "$app_env"
fi

exec docker-entrypoint.sh "$@"
