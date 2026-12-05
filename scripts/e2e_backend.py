"""Run the local Django server with a deterministic openFDA response for Playwright."""

import json
import os
from io import BytesIO
from unittest.mock import patch

import django
from django.conf import settings
from django.core.management import call_command


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vert.settings")
    django.setup()
    database = settings.DATABASES["default"]
    if not settings.DEBUG or database.get("HOST") not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Run this fixture server with the isolated local PostgreSQL settings.")

    report = {"results": [{"drug": [{
        "brand_name": "Fixture medication",
        "active_ingredients": [{"name": "Fixture ingredient"}],
    }]}]}
    body = json.dumps(report).encode()
    with patch("apps.medication_catalog.openfda.urlopen", side_effect=lambda *args, **kwargs: BytesIO(body)):
        port = os.environ.get("VERT_E2E_DJANGO_PORT", "8000")
        call_command("runserver", f"127.0.0.1:{port}", use_reloader=False)


if __name__ == "__main__":
    main()
