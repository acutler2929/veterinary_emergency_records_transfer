# JakesTest verification

Verified locally on December 2, 2026 with PostgreSQL 17.12, Python 3.11.5, Django 5.2.20, Node 24.22.1, and pnpm 11.28.7. The PostgreSQL cluster used loopback port `55432`.

## Git and database

Both branch merges used the latest fetched tips. `origin/main` at `0642dfc` already contained the heads of `gage-dev`, `alice-dev`, `development`, and `Jake's-Branch`. The separate worktree merged `frontend-jake` at `32d1755` and `database-dev` at `e1f5d61`. Both Git branch merges completed automatically. The separate carryover of local frontend changes required combining the latest dashboard assertions with new catalog request assertions in `frontend/src/test/api.test.js`.

The original working tree provided the latest frontend files and the optional Green Book catalog code. Its existing SQLite database and unrelated working files stayed in the original checkout.

| Check | Result |
| --- | --- |
| Bootstrap isolated PostgreSQL and repeat bootstrap | Passed both runs. The second reused the roles, database, and secret files. |
| Fresh PostgreSQL migration and grant verification | Passed. All migrations applied. The scoped database roles held the expected privileges. |
| Django system checks, migration plan, model drift, and regular app-role connection | Passed. Django connected as `vert_app` to PostgreSQL 17.12. |
| Django tests on PostgreSQL | 37 passed, 0 failed |
| Django tests on in-memory SQLite | 37 passed, 0 failed |
| Live openFDA smoke check | A signed-in request for `carprofen` returned `Carprofen`, source `openfda`, and classification `NOT_REVIEWED`. |

## Frontend checks

| Check | Result |
| --- | --- |
| Vitest unit and component suite | 85 passed across 5 files, 0 failed |
| Existing Playwright provider suite in Edge | 11 passed, 0 failed |
| Full-stack Playwright workflow in Edge | 1 passed, 0 failed |
| ESLint | Passed |
| Vite production build | Passed. Django resolved the app shell and both static assets on three direct routes. |

Browser verification found the development routing conflict and a blank visit-reason payload. Development now uses `/` while Django build assets use `/static/`. Omitting an empty reason lets Django use the supplied presenting concern. The final full-stack run verified provider persistence, owner visibility, a denied owner write, and a filtered owner lookup.

## Full-stack workflow

Run this smoke test only with an isolated local PostgreSQL database seeded with fictional accounts. It creates a new owner account and records on each run. The fixture backend mocks only the outbound openFDA HTTP call.

In the first terminal, activate the virtual environment and use the database setup from [DATABASE.md](DATABASE.md). Seed the fictional accounts, then start the fixture server on port 8000.

```powershell
python manage.py seed_demo
python -m scripts.e2e_backend
```

Run this in a second terminal with the same virtual environment and Django settings.

```powershell
$env:VERT_E2E_PASSWORD = Read-Host 'Password for the fictional demo accounts'
$env:VERT_E2E_PYTHON = (Get-Command python).Source
pnpm --dir frontend test:e2e live.spec.js
Remove-Item Env:VERT_E2E_PASSWORD
```

The test signs in through React and creates an owner, pet, visit, and medication. It searches the fixture FDA response through the real Django catalog route, then reloads and verifies the persisted record and provenance. It links a fictional owner account, uses a fresh browser session to check the same pet and visit, and asserts that writing clinical data is denied and another owner's profile returns 404.

## Coverage boundaries

Hosted HTTPS and email, backup restoration, cross-clinic emergency access, media storage, and vaccination restore or entry are outside this local verification. The [integration handoff](BACKEND_INTEGRATION_TODO.md) lists the decisions behind those limits.

## File inventory

Added (`A`) and modified (`M`) files compared with `origin/main` at `0642dfc`.

```text
A	.env.example
M	.gitignore
A	API.md
M	BACKEND_INTEGRATION_TODO.md
A	DATABASE.md
M	MVP_REQUIREMENTS_COVERAGE.md
M	TESTING_RESULTS.md
A	apps/__init__.py
A	apps/medication_catalog/__init__.py
A	apps/medication_catalog/admin.py
A	apps/medication_catalog/management/__init__.py
A	apps/medication_catalog/management/commands/__init__.py
A	apps/medication_catalog/management/commands/import_green_book.py
A	apps/medication_catalog/migrations/0001_initial.py
A	apps/medication_catalog/migrations/__init__.py
A	apps/medication_catalog/models.py
A	apps/medication_catalog/openfda.py
A	apps/medication_catalog/tests.py
A	apps/medication_catalog/views.py
M	apps/vert_core/admin.py
M	apps/vert_core/forms.py
M	apps/vert_core/frontend_api.py
A	apps/vert_core/frontend_api_urls.py
M	apps/vert_core/frontend_auth.py
A	apps/vert_core/management/commands/db_grants.py
M	apps/vert_core/management/commands/seed_demo.py
A	apps/vert_core/migrations/0011_integrated_records.py
A	apps/vert_core/migrations/0012_migrate_legacy_access.py
M	apps/vert_core/models.py
A	apps/vert_core/record_changes.py
A	apps/vert_core/record_payloads.py
M	apps/vert_core/roles.py
A	apps/vert_core/test_styled_model_form.py
M	apps/vert_core/tests.py
M	apps/vert_core/tests_frontend_auth.py
A	apps/vert_core/tests_frontend_records.py
M	frontend/README.md
A	frontend/e2e/live.spec.js
M	frontend/e2e/provider.spec.js
M	frontend/src/App.jsx
M	frontend/src/components/AppLayout.jsx
A	frontend/src/components/AttachmentPicker.jsx
A	frontend/src/components/Brand.jsx
A	frontend/src/components/MedicationCombobox.jsx
A	frontend/src/components/Navigation.jsx
M	frontend/src/components/ui.jsx
M	frontend/src/context/WorkspaceContext.jsx
M	frontend/src/forms/RecordForm.jsx
M	frontend/src/forms/fields.js
M	frontend/src/pages/Account.jsx
M	frontend/src/pages/AuthPages.jsx
M	frontend/src/pages/Dashboard.jsx
M	frontend/src/pages/Details.jsx
M	frontend/src/pages/Directories.jsx
M	frontend/src/preview/sampleData.js
M	frontend/src/services/api.js
M	frontend/src/styles.css
M	frontend/src/test/App.test.jsx
A	frontend/src/test/FrontendUpdates.test.jsx
M	frontend/src/test/RecordForm.test.jsx
M	frontend/src/test/api.test.js
M	frontend/src/test/setup.js
M	frontend/src/test/validation.test.js
A	frontend/src/utils/labels.js
M	frontend/src/utils/validation.js
M	frontend/vite.config.js
M	readme.md
M	requirements.txt
A	scripts/db/bootstrap.py
A	scripts/e2e_backend.py
M	vert/frontend_test_settings.py
M	vert/settings.py
A	vert/settings_base.py
A	vert/settings_owner.py
M	vert/urls.py
```

The database branch also removed tracked Python bytecode and `db.sqlite3`. The original checkout still contains its local database.
