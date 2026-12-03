# Isolated test database. Do not use this module for development or deployment.
from .settings_base import *  # noqa: F403

SECRET_KEY = "vert-isolated-unit-tests-only"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
