from allauth.account.auth_backends import AuthenticationBackend
from django.core.exceptions import ValidationError

from .development import DEVELOPMENT_USERNAME, development_account_enabled
from .normalize import normalize_phone


def phone_account(text):
    """The one active account whose owner record has this phone number, or None.
    A phone shared by more than one account signs in nobody, so a household can't reach each other's records."""
    if not isinstance(text, str) or not any(ch.isdigit() for ch in text):
        return None
    try:
        phone = normalize_phone(text)
    except ValidationError:
        return None
    if not phone:
        return None
    from .models import Owner

    accounts = {owner.user for owner in Owner.objects.filter(
        phone=phone, user__isnull=False, user__is_active=True, archived_at__isnull=True,
    ).select_related("user")}
    return accounts.pop() if len(accounts) == 1 else None


class VERTAuthenticationBackend(AuthenticationBackend):
    """Sign in with a username or email (allauth), or with the phone number on a pet owner's record (ADR-0049)."""

    def authenticate(self, request, **credentials):
        user = super().authenticate(request, **credentials)
        if user is None and credentials.get("password"):
            account = phone_account(credentials.get("username"))
            if account is not None:
                user = super().authenticate(request, **{**credentials, "username": account.get_username()})
        return user

    def user_can_authenticate(self, user):
        if user.get_username() == DEVELOPMENT_USERNAME and not development_account_enabled():
            return False
        return super().user_can_authenticate(user)
