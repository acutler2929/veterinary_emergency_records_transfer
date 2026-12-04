from allauth.account.auth_backends import AuthenticationBackend

from .development import DEVELOPMENT_USERNAME, development_account_enabled


class VERTAuthenticationBackend(AuthenticationBackend):
    def user_can_authenticate(self, user):
        if user.get_username() == DEVELOPMENT_USERNAME and not development_account_enabled():
            return False
        return super().user_can_authenticate(user)
