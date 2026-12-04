"""
Django settings for vert project.
"""

import os

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv


from .settings_base import *  # noqa: F403
from .settings_base import BASE_DIR

load_dotenv(os.environ.get("VERT_ENV_FILE") or BASE_DIR / ".env")

def _required_env(name):
    value = os.environ.get(name)
    if not value:
        raise ImproperlyConfigured(f"The environment variable {name} is not set. " "Run scripts/db/bootstrap.py (see DATABASE.md).")
    return value

def _int_env(name, default):
    value = os.environ.get(name) or default
    try:
        return int(value)
    except ValueError:
        raise ImproperlyConfigured(f"The environment variable {name} must be a whole number (see DATABASE.md).") from None

def _is_local_host(host):
    return host in ("localhost", "127.0.0.1", "::1") or host.startswith("/")

def _bool_env(name):
    return os.environ.get(name) in ("True", "true", "1")

SECRET_KEY = _required_env("SECRET_KEY")
DEBUG = os.environ.get("DEBUG") in ("True", "true", "1")
VERT_SEED_DEVELOPMENT_ACCOUNT = _bool_env("VERT_SEED_DEVELOPMENT_ACCOUNT")
if DEBUG and _bool_env("VERT_CONSOLE_EMAIL"):
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
ALLOWED_HOSTS = [host.strip() for host in os.environ.get("ALLOWED_HOSTS", "").split(",") if host.strip()]

_HTTPS_ONLY = _bool_env("HTTPS_ONLY")
SECURE_SSL_REDIRECT = _HTTPS_ONLY
SESSION_COOKIE_SECURE = _HTTPS_ONLY
CSRF_COOKIE_SECURE = _HTTPS_ONLY
SECURE_HSTS_SECONDS = _int_env("HSTS_SECONDS", 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = _bool_env("HSTS_INCLUDE_SUBDOMAINS")
SECURE_HSTS_PRELOAD = _bool_env("HSTS_PRELOAD")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if _bool_env("BEHIND_HTTPS_PROXY") else None
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if origin.strip()]

_DB_HOST = os.environ.get("DB_HOST") or "localhost"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _required_env("DB_NAME"),
        "USER": _required_env("DB_USER"),
        "PASSWORD": _required_env("DB_PASSWORD"),
        "HOST": _DB_HOST,
        "PORT": os.environ.get("DB_PORT") or "5432",
        "CONN_MAX_AGE": _int_env("DB_CONN_MAX_AGE", 0),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"sslmode": os.environ.get("DB_SSLMODE") or ("prefer" if _is_local_host(_DB_HOST) else "require")},
    }
}

OPENFDA_API_KEY = os.environ.get("OPENFDA_API_KEY", "")
