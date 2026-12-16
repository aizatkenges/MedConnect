"""Token refresh endpoint of the users app.

The lifetimes of the tokens are set in SIMPLE_JWT in settings/base.py.
"""

from typing import Any

from django.utils.translation import gettext_lazy
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenRefreshView

from apps.users.decorators import rate_limit
from apps.users.models import User

# Names of the response headers with the tokens.
ACCESS_TOKEN_HEADER = "X-Access-Token"
REFRESH_TOKEN_HEADER = "X-Refresh-Token"


class UserTokenRefreshSerializer(TokenRefreshSerializer):
    """Check the refresh token and create a new access token."""

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        """Return the new access token, a deleted user gets 401."""
        try:
            return super().validate(attrs)
        except User.DoesNotExist as error:
            raise AuthenticationFailed(
                gettext_lazy("Incorrect email or password.")
            ) from error


class UserTokenRefreshView(TokenRefreshView):
    """POST /users/token/refresh - the new access token in a header."""

    serializer_class = UserTokenRefreshSerializer

    @rate_limit(scope="ip", requests=10, period="minute")
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Return the new access token in the X-Access-Token header.

        10 requests per minute from one IP.
        """
        response: Response = super().post(request, *args, **kwargs)
        access: str | None = response.data.pop("access", None)
        if access:
            response[ACCESS_TOKEN_HEADER] = access
        return response
