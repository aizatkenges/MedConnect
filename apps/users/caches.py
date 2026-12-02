from typing import Optional

from django.core.cache import cache

from apps.users.models import User


class PreferredLanguageCache:

    KEY_PREFIX = "preferred_language"
    TIMEOUT = 60 * 60 * 24

    @classmethod
    def make_key(cls, user_id: int | str) -> str:
        return f"{cls.KEY_PREFIX}:{user_id}"

    @classmethod
    def get(cls, user_id: int | str) -> Optional[str]:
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
        cache.set(cls.make_key(user_id), language, timeout=cls.TIMEOUT)

    @classmethod
    def delete(cls, user_id: int | str) -> None:
        cache.delete(cls.make_key(user_id))
