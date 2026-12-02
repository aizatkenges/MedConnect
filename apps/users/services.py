from typing import Any

from django.utils.translation import gettext_lazy

from apps.users.caches import PreferredLanguageCache
from apps.users.exceptions import BusinessRuleError
from apps.users.models import Role, User


class UserService:

    @staticmethod
    def register(data: dict[str, Any]) -> User:
        if data.get("role") == Role.ADMIN:
            raise BusinessRuleError(gettext_lazy("You can not register as an admin."))
        return User.objects.create_user(**data)

    @staticmethod
    def update_profile(user: User, data: dict[str, Any]) -> User:
        for field, value in data.items():
            setattr(user, field, value)
        user.save()
        PreferredLanguageCache.delete(user_id=user.pk)
        return user

    @staticmethod
    def delete_account(user: User) -> None:
        user.is_active = False
        user.save(update_fields=["is_active"])
        user.delete()
        PreferredLanguageCache.delete(user_id=user.pk)
