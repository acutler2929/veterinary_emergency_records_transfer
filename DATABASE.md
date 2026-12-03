# PostgreSQL setup

Use a dedicated local PostgreSQL server or cluster for this branch. The bootstrap defaults to port `5432`. To target a different local cluster, supply its port and loopback address.

```powershell
python scripts/db/bootstrap.py --host 127.0.0.1 --port 55432
python manage.py migrate --settings=vert.settings_owner
python manage.py db_grants --settings=vert.settings_owner
python manage.py showmigrations
python manage.py migrate --check --settings=vert.settings_owner
python manage.py makemigrations --check --dry-run
```

The bootstrap connects with a local PostgreSQL administrative login. On Windows it defaults to `postgres`. Use `--superuser` to select another local administrative login. The script creates the `vert` database and three PostgreSQL roles. It writes generated application and migration credentials to `.env` and `.env.owner`, both ignored by Git.

| Database role | Purpose |
| --- | --- |
| `vert_owner` | Owns the database, creates the separate Django test database, and runs migrations and grants |
| `vert_app` | Runs the web app and ordinary management commands. It can archive clinical records through updates. |
| `vert_readonly` | Optional inspection account. Bootstrap leaves its password unset. Grants hide sessions, email confirmation records, and password hashes. |

Run `db_grants` as the owner after migrations. It verifies that `vert_app` lacks delete access on the clinical tables and write access on migration history. `.env.example` lists the connection, cookie, HTTPS, trusted origin, and optional openFDA settings.

### Starting over

For a different local cluster, use a fresh checkout or worktree with its own `.env` files. An existing role with a missing credentials file needs a database administrator to restore its credentials or rotate them and update the corresponding local file. Keep existing clusters and source data intact when preparing a test environment.

## Schema and data migration

- The Django account remains `auth.User`. `Profile` holds the VERT role, approval timestamp, and provider's clinic. An owner account links one-to-one to `Owner.user`.
- `Owner` and `Pet` have a managing clinic. `PetOwnership` keeps active and archived relationships and enforces one active primary owner per pet. React edits the primary relationship. Additional associations can be managed in Django admin.
- `Pet` records birth date and estimate separately, along with adoption, weight, reproductive and microchip states. `HealthEntry` stores recorded allergies and chronic conditions. The pet retains separate `unknown`, `absent`, and `recorded` states for allergies, chronic conditions, and procedure notes.
- `Visit` holds visits, checkups, and procedures with clinical documentation, schedule status, and clinic attribution. `Medication` belongs to a pet and optionally a visit for that pet. The application stores manual directions and a snapshot of selected FDA name and provenance.
- `0011_integrated_records` creates the new schema and reconciles the profile. `0012_migrate_legacy_access` maps legacy role values and copies safely identifiable linked owner details. Legacy staff and owners require approval, and clinic assignment requires review. The legacy tables from the `0010` baseline remain in place.
- The earlier `0003` migration already removed the original clinical tables. If a database is still on `0001` or `0002`, export those tables on a copy before migrating and plan an explicit import. For an existing PostgreSQL or SQLite database, take a backup and check its actual migration history before selecting an upgrade path.

## Approve real accounts

Use `python manage.py createsuperuser` to create the local Django admin account, then sign in at `/admin/`. On the account's profile, set the role and approval time. Set an active clinic for a veterinarian or clinic staff member. For a pet owner, set the owner role and link the account on the matching owner record. The React provider enrollment page remains pending sponsor approval.

## Deployment decisions

The integration was verified on a dedicated loopback PostgreSQL cluster. A hosted deployment still needs environment-specific HTTPS and proxy settings, a migration and restore procedure, and email configuration for allauth account recovery. Keep React, `/api/`, and `/accounts/` on the same origin.
