from collections.abc import Callable
from functools import wraps
from typing import Any, Literal

from django.core.cache import cache
from django.utils.translation import gettext as _
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.status import HTTP_429_TOO_MANY_REQUESTS

RateLimitScope = Literal["user", "ip", "user_or_ip"]
RateLimitPeriod = Literal["second", "minute"]

PERIOD_SECONDS: dict[str, int] = {
    "second": 1,
    "minute": 60,
}


def get_client_ip(request: Request) -> str:
    """Return the IP address of the client."""
    return request.META.get("REMOTE_ADDR", "unknown")


def _identifier(scope: RateLimitScope, request: Request) -> str:
    """Build the part of the cache key that identifies the client."""
    user = request.user
    ip = get_client_ip(request)

    if scope == "ip":
        return f"ip.{ip}"
    if scope == "user" and user.is_authenticated:
        return f"user.{user.pk}"
    if scope == "user_or_ip" and user.is_authenticated:
        return f"user.{user.pk}"
    # anonymous clients are limited by IP for both "user" and "user_or_ip"
    return f"ip.{ip}"


def rate_limit(
    scope: RateLimitScope,
    requests: int,
    period: RateLimitPeriod,
) -> Callable:
    """Limit how many times a ViewSet method can be called.

    scope:    "user" - per authenticated user,
              "ip" - per client IP,
              "user_or_ip" - per user if logged in, otherwise per IP.
    requests: allowed number of calls in one period.
    period:   "second" or "minute".

    Counters live in Redis (Django cache). Use it below @action.
    """
    if scope not in ("user", "ip", "user_or_ip"):
        raise ValueError("Scope must be user, ip or user_or_ip.")
    if period not in PERIOD_SECONDS:
        raise ValueError("Period must be second or minute.")
    if requests < 1:
        raise ValueError("The request limit must be greater than zero.")

    timeout = PERIOD_SECONDS[period]

    def decorator(view_method: Callable) -> Callable:
        @wraps(view_method)
        def wrapper(
            self: Any,
            request: Request,
            *args: Any,
            **kwargs: Any,
        ) -> Response:
            cache_key = (
                f"rate-limit:{view_method.__qualname__}:"
                f"{scope}:{_identifier(scope, request)}"
            )

            # add() is atomic: creates the counter only if it is missing
            if cache.add(cache_key, 1, timeout=timeout):
                count = 1
            else:
                try:
                    count = cache.incr(cache_key)
                except ValueError:  # key expired between add() and incr()
                    cache.set(cache_key, 1, timeout=timeout)
                    count = 1

            if count > requests:
                response = Response(
                    data={
                        "detail": _("Request limit exceeded. Try again later.")
                    },
                    status=HTTP_429_TOO_MANY_REQUESTS,
                )
                response["Retry-After"] = str(timeout)
                return response

            return view_method(self, request, *args, **kwargs)

        return wrapper

    return decorator
