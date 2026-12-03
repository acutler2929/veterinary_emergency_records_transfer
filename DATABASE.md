# PostgreSQL setup

Use a dedicated local PostgreSQL server or cluster for this branch. The bootstrap defaults to port 5432. Supply the loopback address and port for your isolated cluster.

```powershell
python scripts/db/bootstrap.py --host 127.0.0.1 --port 55432
python manage.py migrate --settings=vert.settings_owner
python manage.py db_grants --settings=vert.settings_owner
python manage.py showmigrations vert_core --settings=vert.settings_owner
python manage.py migrate --check --settings=vert.settings_owner
python manage.py makemigrations --check --dry-run --settings=vert.settings_owner
```

The bootstrap connects with a local PostgreSQL administrative login. On Windows it defaults to `postgres`. Use `--superuser` to select another local administrative login. The script creates the `vert` database and three roles. It writes generated application and migration credentials to `.env` and `.env.owner`, both ignored by Git.

| Database role | Purpose |
| --- | --- |
| `vert_owner` | Owns the database, creates the separate Django test database, and runs migrations and grants. |
| `vert_app` | Runs the web app and ordinary management commands. It archives clinical records through updates. |
| `vert_readonly` | Optional inspection account. Bootstrap leaves its password unset. Grants hide sessions, email confirmations, and password hashes. |

Run `db_grants` as the owner after migrations. It verifies that `vert_app` lacks delete access on the clinical tables and write access on the migration history. The example environment file lists connection, cookie, HTTPS, trusted origin, and optional openFDA settings. [.env.example](.env.example)

## Rehearse an upgrade on a restored copy

1. Record the source database's actual migration history before switching branches. For example, run `python manage.py showmigrations vert_core --settings=vert.settings_owner` from the source checkout. Export a PostgreSQL custom-format backup with `pg_dump` as the database owner. Keep it alongside the source environment's server and application version information.
2. Start a separate loopback PostgreSQL cluster. Bootstrap it from a worktree with its own environment files, then restore the dump into the empty target `vert` database before applying any migrations. Confirm the source and destination ports are different and the destination credentials are in that worktree's `.env` and `.env.owner`.
3. Run the migration, grants, and checks above against the restored copy. Compare record counts, sample primary keys and associations, owner and provider permissions, and medication provenance before selecting any further upgrade.

This example uses port 55431 for the source and port 55432 for the target.

```powershell
New-Item -ItemType Directory -Force .\backups | Out-Null
pg_dump --host=127.0.0.1 --port=55431 --username=vert_owner --dbname=vert --format=custom --file=.\backups\vert-before-gage.dump
pg_restore --list .\backups\vert-before-gage.dump
pg_restore --host=127.0.0.1 --port=55432 --username=vert_owner --dbname=vert --no-owner --no-acl --single-transaction --exit-on-error .\backups\vert-before-gage.dump
```

The Git ignore rules exclude database dumps and `.env` files. Keep the original database and backup available while testing. To return to the original schema after an upgrade, restore the backup into a separate database and use the matching source revision.

If existing PostgreSQL roles have lost their corresponding credentials files, have the database administrator recover or rotate those credentials before connecting. Use a fresh worktree and new isolated cluster for an independent test.

## Supported migration paths

The active graph follows Gage's migrations `0011_clinic_and_profile_columns` through `0018_health_entry_visit_medication`. It ends at `0020_backfill_verified_record_scope`. The earlier JakesTest migration definitions remain available outside Django's active migration package for upgrade verification. [Previous JakesTest migrations](apps/vert_core/migration_history/)

| Database before upgrade | Migration behavior |
| --- | --- |
| Empty PostgreSQL | Applies the normal Django chain, including Gage's schema and the React record extensions. |
| Existing database at the shared `0010` baseline | Maps legacy role values and applies the schema migrations. Administrators and providers still need explicit approval before newly migrated profiles can access records. |
| Gage or `database-dev` already at `0018` | Adds missing React record fields and derives clinic scope only where the existing records agree. Existing primary keys and relationships remain. |
| Previous JakesTest with both `0011_integrated_records` and `0012_migrate_legacy_access` applied | Verifies existing tables, columns, types, nullability, keys, and named constraints before reusing their schema. Applies Gage's additional database changes and preserves existing approvals, clinical data, ownership, and FDA snapshots. |

A database with only one previous JakesTest migration receipt stops for recovery. Finish the prior migration from its original revision on a working copy, or restore a complete backup. A structural mismatch also stops the upgrade. Investigate the restored copy before proceeding. Gage's case-insensitive uniqueness rule for nonblank account emails stops if multiple accounts share an email ignoring case. Resolve those accounts with an administrator before retrying. Keep the canonical migration history and use normal Django migrations.

The original Gage role migration automatically set approval timestamps on old administrator and medical-provider profiles. For databases that already ran that version, the upgrade preserves existing timestamps and approver information. Review legacy approvals with the team, especially approval timestamps with no recorded approver.

The historical `0003` already removed the original clinical tables. For a database still on `0001` or `0002`, export the old clinical data from a copy and plan a separate import. The current bridge preserves surviving `User` and `PetOwner` records. If `MedicalProvider` still holds legacy rows when `0014` runs, PostgreSQL retains a copy in `vert_archive.medical_provider`, outside the application roles' normal schema grants. Databases that already applied Gage's original `0014` need an earlier backup for details removed by that migration.

## Record scope and model extensions

- `Owner` and `Pet` have a managing clinic. For existing Gage rows, a pet's active visits must all identify the same active clinic. An owner's active pets must all resolve to the same active clinic. Owners and pets with insufficient or conflicting evidence remain unassigned for administrator review. Previous JakesTest clinic assignments and unassigned values are preserved.
- `PetOwnership` retains both active and archived links. It enforces one active primary owner per pet. When legacy Gage data has multiple primary links, migration keeps the earliest link primary and retains the other links as secondary owners. React edits the primary relationship. A separate workflow for managing secondary relationships remains a team decision.
- `Pet` keeps birth dates, estimate flags, free-text age, adoption, weight, reproductive status, and microchip status. `HealthEntry` stores recorded allergies and chronic conditions. The pet retains distinct `unknown`, `absent`, and `recorded` states, including for procedure notes.
- `Visit` stores visits, checkups, procedures, and clinic attribution. `Medication` belongs to a pet and can link to a visit for that pet. Medication records keep clinician-entered directions and the saved FDA name and provenance.

## Approve accounts

Create a local Django superuser with `python manage.py createsuperuser` and sign in at `/admin/`. On the account's profile, set the role and an approval time. Assign an active clinic to a veterinarian or clinic staff member. For a pet owner, set the owner role and link the account from the correct owner record. Review unassigned records and confirm the clinic before giving a provider access. The React provider enrollment page remains pending a team decision.

## Verification and deployment

SQLite and PostgreSQL tests cover fresh migrations, both historical checkpoints, and role mapping from the shared baseline. [Testing results](TESTING_RESULTS.md)

Deployment still needs environment-specific HTTPS and proxy settings, allauth email delivery for recovery, and a tested backup and restore procedure. Serve React, `/api/`, and `/accounts/` on the same origin.
