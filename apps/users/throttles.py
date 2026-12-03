from typing import Any, Optional, Type

from django.core.cache import cache

from rest_framework.request import Request as DRFRequest
from rest_framework.throttling import BaseThrottle


class RedisRateThrottle(BaseThrottle):

    KEY_PREFIX = "throttle"

    name: str = "default"
    scope_type: str = "user"
    limit: int = 10
    period: int = 60

    def __init__(self) -> None:
        self.key: Optional[str] = None

    def get_identifier(self, request: DRFRequest) -> str:
        user: Any = request.user
        if self.scope_type == "user" and user and user.is_authenticated:
            return f"user:{user.pk}"
        return f"ip:{self.get_ident(request)}"

    def allow_request(self, request: DRFRequest, view: Any) -> bool:
        self.key = f"{self.KEY_PREFIX}:{self.name}:{self.get_identifier(request)}"

        cache.add(self.key, 0, timeout=self.period)
        try:
            counter: int = cache.incr(self.key)
        except ValueError:
            cache.set(self.key, 1, timeout=self.period)
            counter = 1

        return counter <= self.limit

    def wait(self) -> Optional[float]:
        ttl = getattr(cache, "ttl", None)
        if ttl and self.key:
            remaining: Optional[int] = ttl(self.key)
            if remaining:
                return float(remaining)
        return float(self.period)


def build_throttle(
    name: str,
    scope_type: str,
    limit: int,
    period: int,
) -> Type[RedisRateThrottle]:
    return type(
        f"{name.title().replace('_', '')}Throttle",
        (RedisRateThrottle,),
        {
            "name": name,
            "scope_type": scope_type,
            "limit": limit,
            "period": period,
        },
    )


MINUTE = 60

LoginThrottle = build_throttle("login", "ip", 5, MINUTE)
RegisterThrottle = build_throttle("register", "ip", 3, MINUTE)
