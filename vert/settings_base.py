"""Settings shared by PostgreSQL deployments and the isolated unit tests."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Uploaded pet photos (ADR-0048). Nothing here is served directly: each photo goes through an access check.
MEDIA_ROOT = Path(os.environ.get("VERT_MEDIA_ROOT") or BASE_DIR / "media")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "apps.vert_core",
    "apps.medication_catalog",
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
        "DIRS": [BASE_DIR / "apps/vert_core/dist", BASE_DIR / "templates"],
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
FRONTEND_DIST_DIR = BASE_DIR / "apps/vert_core/dist"
STATICFILES_DIRS = [FRONTEND_DIST_DIR] if FRONTEND_DIST_DIR.is_dir() else []
STATIC_ROOT = BASE_DIR / "staticfiles"  # This is the directory where Django will collect static files (production only)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Backend class for authentication using django-allauth
AUTHENTICATION_BACKENDS = [
    "apps.vert_core.auth_backend.VERTAuthenticationBackend",
    ]

SITE_ID = 1

ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_LOGIN_METHODS = {"username", "email"}

LOGIN_URL = "/accounts/login/"

LOGIN_REDIRECT_URL = "/"
