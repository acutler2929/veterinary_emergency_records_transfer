from django.conf import settings


DEVELOPMENT_USERNAME = "vert"
DEVELOPMENT_CLINIC = "VERT Demo Clinic"


def development_account_enabled():
    host = settings.DATABASES["default"].get("HOST", "")
    return (
        settings.DEBUG
        and getattr(settings, "VERT_SEED_DEVELOPMENT_ACCOUNT", False)
        and host in ("", "localhost", "127.0.0.1", "::1", "db")
    )
