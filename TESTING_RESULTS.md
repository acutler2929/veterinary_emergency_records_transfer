# JakesTest verification

## Running Compose application review

The original `localhost:8000` stack was serving the `ef43370` React build and PostgreSQL 17.12 as `vert_app`. The served HTML and JavaScript matched the workspace build byte for byte. A fresh Chrome session sent the correct `{login,password}` request, and both the network response and container log reported HTTP 400. PostgreSQL held zero accounts, including the requested `vert` login and the optional role demos. The registration screen showed its old placeholder and the API route returned 404. The running Django catalog had zero imported Green Book products. Its empty query returned no options, although typed FDA searches returned results.

The earlier totals included the same Django suite on two databases and a browser fixture that seeded accounts and mocked FDA. The current [workflow checklist](FRONTEND_WORKFLOWS.md) distinguishes those test methods from the browser against the real Compose service. The live browser also reproduced an edit-loading race that could erase the first change after opening an existing record. The form now waits for the record before accepting edits.

| Test method | Final result |
| --- | --- |
| Real Chrome, isolated Compose and PostgreSQL | 4 workflow cases passed, 0 failed. Covered signup and admin approval, all supported roles, CRUD and archiving, catalog suggestions, real Carprofen selection, and local password recovery entry. |
| Real Chrome after Compose container recreation | 1 passed, 0 failed. The same edited owner, pet, visit, and medication were available. The seeded account ID, password hash and clinic stayed the same. |
| Real Chrome smoke on `localhost:8000` | Passed. The current bundle loaded, `vert` signed in and out, invalid credentials showed a useful error, live FDA options appeared, mobile clinics rendered, and registration opened. The guarded audit route and unmatched-page fallback also rendered. |
| Real Chrome recovery smoke on isolated Compose | Passed. Opened the local console-email reset link, changed the fictional owner's password, and signed in through React with the new password. |
| Existing provider browser tests with mocks and preview | 11 passed, 0 failed. |
| Isolated Django tests on PostgreSQL | 51 passed, 0 failed. |
| Isolated Django tests on SQLite | 51 passed, 0 failed. No migration drift. |
| Vitest | 100 passed across 6 files, 0 failed. |
| ESLint, production build and original Compose refresh | Passed. PostgreSQL volume retained, migration `0021` applied, and the deployed HTML, JavaScript, auth and medication source matched the workspace build. |

### Reproduce the isolated browser review

Use a separate Compose project. The browser suite writes fictional records, submits a fictional enrollment, and approves it through Django admin. The isolated database and known test users stay separate from the ordinary `localhost:8000` stack.

```powershell
$env:VERT_HTTP_PORT = '18081'
$env:VERT_DOCKER_IMAGE = 'vert-jakestest:browser-qa'
$env:VERT_CONSOLE_EMAIL = 'True'
docker compose -p vertbrowserqa up --build -d
docker compose -p vertbrowserqa exec web python manage.py seed_demo
docker compose -p vertbrowserqa exec web python manage.py createsuperuser --username compose_review_admin
$env:VERT_COMPOSE_BROWSER_URL = 'http://localhost:18081'
$env:VERT_COMPOSE_DEMO_PASSWORD = Read-Host 'Fictional seed account password'
$env:VERT_COMPOSE_ADMIN_PASSWORD = Read-Host 'Fictional review superuser password'
$env:VERT_COMPOSE_RECEIPT = Join-Path ([IO.Path]::GetTempPath()) 'vert-compose-browser-receipt.json'
$env:VERT_COMPOSE_TEST_CONSOLE_EMAIL = '1'
$env:PLAYWRIGHT_CHANNEL = 'chrome'
pnpm --dir frontend test:e2e compose.spec.js --grep-invert 'after a Compose restart'
docker compose -p vertbrowserqa down
docker compose -p vertbrowserqa up -d
$env:VERT_COMPOSE_RESTART_CHECK = '1'
pnpm --dir frontend test:e2e compose.spec.js --grep 'after a Compose restart'
```

Keep the receipt and named volumes between the first suite and the restart check. Passwords are for the isolated fixtures. Local console recovery is optional, and the corresponding browser request runs only when the console-email test flag is set.

## December 3 synchronization with `database-dev`

The local checkpoint was `c3e1768`. Gage's seven new commits ran from `00fd81d` through `7c0aa13`. The merge resolved eight file conflicts across Django routes, admin, roles, authentication, the record API, demo seeding, and the React API client and tests. The resolved application has one set of record routes and one active migration chain. The original checkout and the previous Windows PostgreSQL data directory were kept for reference.

Gage's backend, service, serializer, normalization, and seed modules form the base of the merge. Existing `JakesTest` approval and clinic scope, edit versions, archive semantics, FDA provenance, UI behavior, and tests were merged into those modules. The previous spare API modules were removed. Migrations `0019` and `0020` add the required record extensions and conservative clinic assignment. [Migration and access runbook](DATABASE.md)

| Verification | Result |
| --- | --- |
| Fresh PostgreSQL 17.12 on port 55433 | Migrations through `0020`, Django check, model drift, and application-role privilege checks passed. |
| PostgreSQL Django suite | 40 passed, 0 failed, including the Gage, prior `JakesTest`, and shared-baseline migration paths. |
| Actual previous `JakesTest` PostgreSQL copy | Upgraded the copy on port 55434 through `0020`. Clinic, profile, owner, pet, ownership, health, visit, and medication row fingerprints matched before and after. The source database control file was unchanged. |
| SQLite Django suite | 40 passed, 0 failed. |
| Vitest | 87 passed, 0 failed. |
| Existing Playwright provider suite in Chrome | 11 passed, 0 failed. |
| Full-stack Playwright in Chrome with PostgreSQL | 1 passed, 0 failed. Verified provider creation, editing, reloads, and owner access boundaries. |
| Native Django restart and live FDA smoke check | A fresh Django process re-read the browser-created patient, visit findings, and edited FDA-linked medication. A live catalog query returned Carprofen as `NOT_REVIEWED`. |
| Docker Compose 5.8.1 on Ubuntu WSL2 | `docker compose config --quiet` and `docker compose up --build -d` passed. The check created an owner and pet, removed and recreated all containers with volumes retained, then re-read the same pet via the API. |
| ESLint, Vite production build, and Django asset serving | Passed. The built shell and both JS and CSS were served on three direct routes. |
| Demo and preview seeding | Two demo runs produced identical fixture counts and both provider and owner sign-ins worked. Gage's preview seeder created three clinic-scoped datasets on the isolated database. |

The remaining historical results below describe the December 2 checkpoint. Its file inventory is the original integration relative to `origin/main`. To list this synchronization's exact changes, run `git diff --name-status c3e1768 HEAD` from `JakesTest`.

## December 2 integration checkpoint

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
