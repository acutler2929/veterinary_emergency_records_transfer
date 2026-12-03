"""Settings for commands that change structure: migrate, test, db_grants.
The same as vert.settings, but connects as the owner role, whose user and password
are read from the git-ignored .env.owner. Use it with --settings=vert.settings_owner
(see DATABASE.md).
"""
import os

from .settings import *
from .settings import BASE_DIR, DATABASES, _required_env
from dotenv import load_dotenv

load_dotenv(os.environ.get("VERT_OWNER_ENV_FILE") or BASE_DIR / ".env.owner")

DATABASES = {
    "default": {
        **DATABASES["default"],
        "USER": _required_env("DB_OWNER_USER"),
        "PASSWORD": _required_env("DB_OWNER_PASSWORD"),
    }
}
