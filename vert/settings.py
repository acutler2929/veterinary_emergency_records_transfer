"""
Django settings for vert project.
"""

from pathlib import Path
import os

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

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

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "apps.vert_core",
    "allauth",
    "allauth.account",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "vert.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # telling Django where to look for react index.html file. This is the directory where Vite will output the compiled frontend assets
        "DIRS": [BASE_DIR / "apps/vert_core/dist"],
        "DIRS": [os.path.join(BASE_DIR, "templates")],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "vert.wsgi.application"
ASGI_APPLICATION = "vert.asgi.application"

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

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "America/New_York"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "apps/vert_core/dist"]   # This is the directory where Vite will output the compiled frontend assets
STATIC_ROOT = BASE_DIR / "staticfiles"  # This is the directory where Django will collect static files (production only)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Backend class for authentication using django-allauth
AUTHENTICATION_BACKENDS = [
    "allauth.account.auth_backends.AuthenticationBackend",
    ]

SITE_ID = 1

ACCOUNT_EMAIL_VERIFICATION = "none"

LOGIN_URL = "/accounts/login/"

LOGIN_REDIRECT_URL = "/"