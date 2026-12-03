# VERT

Veterinary Emergency Records Transfer pairs a React/Vite interface with Django, PostgreSQL, and django-allauth sessions. `JakesTest` is the local integration branch.

## Run with Docker Compose

Start Docker with Compose available and run this command from the repository root.

```sh
docker compose up --build
```

Open [VERT on port 8000](http://127.0.0.1:8000). Compose builds React into Django, initializes PostgreSQL with generated credentials, runs the migrations and database grant checks, and starts the web app. PostgreSQL stays on the private Compose network. Its data and credentials use named volumes. Set `VERT_HTTP_PORT` to use another loopback port.

For fictional provider and owner logins, run `docker compose exec web python manage.py seed_demo` in a second terminal and supply a password. The `/preview/` route is available immediately. To restart the app, use `docker compose restart web`. Use `docker compose down` to stop the stack and retain its named volumes. Keep the database and both credential volumes together when backing up the Compose environment.

## Run Django and Vite directly

Use Python 3.11 or newer, Node 22.12 or newer, pnpm, and a dedicated local PostgreSQL instance. Run these commands from the repository root after PostgreSQL starts. The activation command shown is for PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/db/bootstrap.py
python manage.py migrate --settings=vert.settings_owner
python manage.py db_grants --settings=vert.settings_owner
python manage.py seed_demo
pnpm --dir frontend install --frozen-lockfile
```

The seed command prompts for a password for the fictional `demo_provider`, `demo_staff`, `demo_admin`, `demo_owner`, and `demo_owner2` accounts. Use `demo_provider` to create clinical records and `demo_owner` to check the read-only views. [Database setup and access](DATABASE.md)

Run `python manage.py runserver` and `pnpm --dir frontend dev` in separate terminals, then open the [Vite development app](http://127.0.0.1:5173). Vite forwards `/api/` and `/accounts/` to Django. To serve the built frontend from Django, run `pnpm --dir frontend build` before starting Django and open the [Django app](http://127.0.0.1:8000). The `/preview/` route shows fictional read-only records without sign-in.

## Verify changes

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check --settings=vert.settings_owner
python manage.py test --settings=vert.settings_owner
pnpm --dir frontend test
pnpm --dir frontend test:e2e provider.spec.js
pnpm --dir frontend build
```

The PostgreSQL test run uses a separate Django test database. For backend checks without PostgreSQL, run `python manage.py test --settings=vert.frontend_test_settings`. Playwright defaults to Edge. Set `PLAYWRIGHT_CHANNEL=chrome` to use installed Chrome. [Full-stack workflow test and results](TESTING_RESULTS.md)

The [API contract](API.md) documents requests and responses. The [integration handoff](BACKEND_INTEGRATION_TODO.md) lists defaults and open team decisions.

## Medication sources

Signed-in medication searches use the [openFDA veterinary adverse-event endpoint](https://open.fda.gov/apis/animalandveterinary/event/). For an optional local fallback, import an official Green Book product report with `python manage.py import_green_book --file path/to/products.xls`. Use `--withdrawals path/to/withdrawals.xls` if you also have the corresponding withdrawal report. See `python manage.py help import_green_book` for supported formats. [FDA Green Book reports](https://animaldrugsatfda.fda.gov/adafda/)
