"""Single-session API token lifecycle."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed


class ExpiringTokenAuthentication(TokenAuthentication):
    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if timezone.now() - token.created >= timedelta(seconds=settings.API_TOKEN_TTL_SECONDS):
            # Only remove the expired key, even if a concurrent login replaced it.
            Token.objects.filter(pk=token.pk).delete()
            raise AuthenticationFailed("Session expired. Please sign in again.")
        return user, token


@transaction.atomic
def rotate_token(user, *, new_password=None, current_token=None):
    """Serialize login and password changes and reject stale password checks."""
    locked = get_user_model().objects.select_for_update().filter(pk=user.pk, is_active=True).first()
    if locked is None or locked.password != user.password:
        raise AuthenticationFailed("Account credentials changed. Please sign in again.")
    if isinstance(current_token, Token) and not Token.objects.filter(
        pk=current_token.pk, user=locked
    ).exists():
        raise AuthenticationFailed("Session changed. Please sign in again.")
    if new_password is not None:
        locked.set_password(new_password)
        locked.save(update_fields=["password"])
    Token.objects.filter(user=locked).delete()
    return Token.objects.create(user=locked)
