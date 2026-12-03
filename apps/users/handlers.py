"""Exception handler of the REST API."""

from typing import Any, Optional

from django.utils.translation import gettext
from rest_framework.exceptions import NotAuthenticated, NotFound, Throttled
from rest_framework.response import Response as DRFResponse
from rest_framework.views import exception_handler


def custom_exception_handler(
    exc: Exception, context: dict[str, Any]
) -> Optional[DRFResponse]:
    """Translate the standard error messages of the REST framework."""
    response: Optional[DRFResponse] = exception_handler(exc, context)
    if response is None:
        return response

    if isinstance(exc, Throttled):
        seconds: int = int(exc.wait or 0)
        response.data = {
            "detail": gettext(
                "Too many requests. Try again in %(seconds)d seconds."
            )
            % {"seconds": seconds}
        }
    elif isinstance(exc, NotAuthenticated):
        response.data = {
            "detail": gettext("Authentication credentials were not provided.")
        }
    elif isinstance(exc, NotFound):
        response.data = {"detail": gettext("Not found.")}

    return response
