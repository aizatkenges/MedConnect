from functools import wraps
from typing import Callable, Literal

from django.core.cache import cache
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.status import HTTP_429_TOO_MANY_REQUESTS

RateLimitScope = Literal["users", "ip", "users_or_ip"]
RateLimitPeriod = Literal["second", "minutes"]


PERIOD_SECONDS = {
    "second": 1,
    "minute": 60,
}

def get_client_ip(request: Request) -> str:
    """Return the IP address of the client."""

    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")

    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    
    return request.META.get("REMOTE_ADDR","unknown")

def rate_limit(
        scope: RateLimitScope,
        requests: int,
        period: RateLimitPeriod,
) -> Callable:
    """Limit how often an endpoint can be requested"""

    if scope not in ("users", "ip", "user_or_ip"):
        raise ValueError(
            "Scope must be user, ip, or user_or_ip."
        )
    if requests < 1:
        raise ValueError(
            "The request limit must be greater than zero."
        )

    timeout = PERIOD_SECONDS[period]

    def decorator(view_method: Callable) -> Callable:

        @wraps(view_method)
        def wrapper(
            self,
            request: Request,
            *args,
            **kwargs,
        ):
            user = request.user
            client_ip = get_client_ip(request)

            if scope == "user":
                identifier = f"user:{user.id}"

            elif scope == "ip":
                identifier = f"ip:{client_ip}"

            elif user.is_authenticated:
                identifier = f"ip: {client_ip}"

            else:
                identifier = f"ip {client_ip}"

            endpoint = f"{request.method}:{request.path}"

            cache_key = (
                f"rate-limit: {scope} : {identifier} : {endpoint}"
            )

            key_created = cache.add(
                cache_key,
                1,
                timeout=timeout,
            )

            if key_created:
                request_count = 1
            else:
                try:
                    request_count = cache.incr(cache_key)
                except ValueError:
                    cache.set(
                        cache_key,
                        1,
                        timeout=timeout,
                    )
                    request_count = 1
            if request_count > requests:
                return Response(
                    data={
                        "detail": (
                            f"Request limit exceeded. "
                            f"Try again one in one {period}"
                        )
                    },
                    status=HTTP_429_TOO_MANY_REQUESTS,
                )
            return view_method(
                self,
                request,
                **args,
                **kwargs,
            )
        return wrapper
    return decorator