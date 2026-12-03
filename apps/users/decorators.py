"""Rate limiting decorator, the request counters are stored in Redis."""

from functools import wraps
from typing import Any, Callable, Literal, Optional

from django.core.cache import cache
from rest_framework.exceptions import Throttled
from rest_framework.request import Request
from rest_framework.throttling import BaseThrottle

RateLimitScope = Literal["user", "ip", "user_or_ip"]
RateLimitPeriod = Literal["second", "minute"]

KEY_PREFIX = "rate-limit"
PERIOD_SECONDS: dict[str, int] = {
    "second": 1,
    "minute": 60,
}


def get_identifier(request: Request, scope: RateLimitScope) -> str:
    """Return who is limited: the user id or the IP address.

    The scope "ip" always uses the IP address. The scopes "user" and
    "user_or_ip" use the user id of an authenticated user and fall back
    to the IP address for an anonymous one.
    """
    user: Any = request.user
    if scope != "ip" and user and user.is_authenticated:
        return f"user:{user.pk}"
    return f"ip:{BaseThrottle().get_ident(request)}"


def get_wait_time(key: str, default: int) -> int:
    """Return how many seconds are left until the counter expires."""
    ttl: Optional[Callable[[str], Optional[int]]] = getattr(cache, "ttl", None)
    if ttl is not None:
        remaining: Optional[int] = ttl(key)
        if remaining:
            return int(remaining)
    return default


def rate_limit(
    scope: RateLimitScope,
    requests: int,
    period: RateLimitPeriod,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Limit how many times the view method can be called.

    Args:
        scope: who is counted, "user", "ip" or "user_or_ip".
        requests: how many requests are allowed during the period.
        period: "second" or "minute".

    When the limit is exceeded the view raises Throttled, so the client
    receives the status 429 with a translated message.

    """
    if scope not in ("user", "ip", "user_or_ip"):
        raise ValueError("Scope must be user, ip or user_or_ip.")
    if period not in PERIOD_SECONDS:
        raise ValueError("Period must be second or minute.")
    if requests < 1:
        raise ValueError("The request limit must be greater than zero.")

    timeout: int = PERIOD_SECONDS[period]

    def decorator(view_method: Callable[..., Any]) -> Callable[..., Any]:
        """Wrap the view method with the counter check."""

        @wraps(view_method)
        def wrapper(
            self: Any, request: Request, *args: Any, **kwargs: Any
        ) -> Any:
            """Count the request and call the view if it is allowed."""
            identifier: str = get_identifier(request, scope)
            key: str = (
                f"{KEY_PREFIX}:{view_method.__qualname__}:{scope}:{identifier}"
            )

            if cache.add(key, 1, timeout=timeout):
                counter: int = 1
            else:
                try:
                    counter = cache.incr(key)
                except ValueError:
                    cache.set(key, 1, timeout=timeout)
                    counter = 1

            if counter > requests:
                raise Throttled(wait=get_wait_time(key, timeout))
            return view_method(self, request, *args, **kwargs)

        return wrapper

    return decorator
