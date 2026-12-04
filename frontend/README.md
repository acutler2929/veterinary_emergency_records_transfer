# VERT React frontend

React and Vite serve the provider and read-only owner workflows. Django handles sign-in, permissions, record persistence, and medication lookup. The fictional `/preview/` route uses separate read-only fixtures.

## Local development

Follow the [repository setup](../readme.md) to initialize PostgreSQL, migrate, and start Django. Run the following in a second terminal from the repository root.

```powershell
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend dev
```

Open [the development app](http://127.0.0.1:5173/login). Vite forwards `/api/` and `/accounts/` to Django at `http://127.0.0.1:8000`. To change the target, copy `frontend/.env.example` to `frontend/.env.local` and edit `DJANGO_DEV_URL`. Use a consistent hostname for browser development so session cookies and CSRF stay on the same origin.

The [API contract](../API.md) covers live capabilities, request payloads, and error responses. The [frontend workflow inventory](../FRONTEND_WORKFLOWS.md) lists what each page does and which browser checks cover it.

The client uses Django’s `/api/frontend/` record routes. Edits and archives carry the version returned by the detail page. Medication search uses `/api/medications/catalog/`, and saving a selected result sends its signed catalog ID. The medication form also accepts a manually entered name.

Provider registration submits a request for review. Applicants can sign in using the submitted email to see their review status. Django admin controls assigned clinics and roles. Recovery opens the Django password reset form and uses the server's email settings.

## Checks

```powershell
pnpm --dir frontend test
pnpm --dir frontend lint
pnpm --dir frontend test:e2e provider.spec.js
pnpm --dir frontend build
```

The provider browser suite starts Vite and uses mock responses for live calls. The [full-stack Playwright test](../TESTING_RESULTS.md) uses real Django sessions and an isolated PostgreSQL database, with the upstream FDA request mocked by the fixture server.

Playwright defaults to Microsoft Edge. To use installed Google Chrome, set `$env:PLAYWRIGHT_CHANNEL = 'chrome'` before running the browser checks.

The build puts the production assets in `apps/vert_core/dist`. Django serves the app shell and maps compiled assets under `/static/` during local runs. For deployment, serve the collected static assets and route the app shell, `/api/`, and `/accounts/` on the same origin. [Database setup and deployment settings](../DATABASE.md)
