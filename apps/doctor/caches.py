"""Redis cache of the specialization list."""

from typing import Any

from django.core.cache import cache

from .models import Specialization


class SpecializationListCache:
    """Keeps the list of all specializations in Redis.

    The list is read on every doctor search, but changes very rarely.
    """

    CACHE_KEY = "doctor:specializations"
    TIMEOUT = 60 * 60  # one hour

    @classmethod
    def get(cls) -> list[dict[str, Any]]:
        """Return the specializations from the cache or the database."""
        from .serializers import SpecializationReadSerializer

        data = cache.get(cls.CACHE_KEY)
        if data is None:
            serializer = SpecializationReadSerializer(
                Specialization.objects.all(), many=True
            )
            data = list(serializer.data)
            cache.set(cls.CACHE_KEY, data, timeout=cls.TIMEOUT)
        return data

    @classmethod
    def delete(cls) -> None:
        """Remove the list from the cache."""
        cache.delete(cls.CACHE_KEY)
