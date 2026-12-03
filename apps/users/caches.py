"""Redis cache of the users app."""

from typing import Optional

from django.core.cache import cache

from apps.users.models import User


class PreferredLanguageCache:
    """Keep the preferred language of the user in Redis.

    The middleware asks for the language on every request, so the
    database is used only when the value is not cached yet.
    """

    KEY_PREFIX = "preferred_language"
    TIMEOUT = 60 * 60 * 24

    @classmethod
    def make_key(cls, user_id: int | str) -> str:
        """Return the cache key of the user."""
        return f"{cls.KEY_PREFIX}:{user_id}"

    @classmethod
    def get(cls, user_id: int | str) -> Optional[str]:
        """Return the language from the cache or from the database."""
        language: Optional[str] = cache.get(cls.make_key(user_id))

        if language is None:
            language = (
                User.objects.filter(id=user_id)
                .values_list("preferred_language", flat=True)
                .first()
            )
            if language is not None:
                cls.set(user_id, language)

        return language

    @classmethod
    def set(cls, user_id: int | str, language: str) -> None:
        """Save the language of the user in the cache."""
        cache.set(cls.make_key(user_id), language, timeout=cls.TIMEOUT)

    @classmethod
    def delete(cls, user_id: int | str) -> None:
        """Remove the language of the user from the cache."""
        cache.delete(cls.make_key(user_id))
