"""JWT tokens of the users app with their own lifetimes."""

from datetime import timedelta
from typing import Any

from django.utils.translation import gettext_lazy
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.users.models import User

ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)
REFRESH_TOKEN_LIFETIME = timedelta(days=1)

# Names of the response headers with the tokens.
ACCESS_TOKEN_HEADER = "X-Access-Token"
REFRESH_TOKEN_HEADER = "X-Refresh-Token"


class UserAccessToken(AccessToken):
    """Access token which lives 15 minutes."""

    lifetime = ACCESS_TOKEN_LIFETIME


class UserRefreshToken(RefreshToken):
    """Refresh token which lives 1 day and creates UserAccessToken."""

    lifetime = REFRESH_TOKEN_LIFETIME
    access_token_class = UserAccessToken


class UserTokenRefreshSerializer(TokenRefreshSerializer):
    """Check the refresh token and create a new access token."""

    token_class = UserRefreshToken

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        """Return the new access token, a deleted user gets 401."""
        try:
            return super().validate(attrs)
        except User.DoesNotExist as error:
            raise AuthenticationFailed(
                gettext_lazy("Incorrect email or password.")
            ) from error


class UserTokenRefreshView(TokenRefreshView):
    """POST /users/token/refresh - new access token in the header."""

    serializer_class = UserTokenRefreshSerializer

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Return the new access token in the body and in the header."""
        response: Response = super().post(request, *args, **kwargs)
        access: str | None = response.data.get("access")
        if access:
            response[ACCESS_TOKEN_HEADER] = access
        return response
