"""Business layer of the users app."""

from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy

from apps.users.caches import PreferredLanguageCache
from apps.users.exceptions import BusinessRuleError
from apps.users.models import Role, User
from apps.users.tasks import send_account_deleted_email, send_welcome_email


class UserService:
    """Business rules of registration, profile update and deletion."""

    @staticmethod
    def register(data: dict[str, Any]) -> User:
        """Create a user and queue the welcome email.

        Nobody can become an admin through the public registration.
        """
        if data.get("role") == Role.ADMIN:
            raise BusinessRuleError(
                gettext_lazy("You can not register as an admin.")
            )

        user: User = User.objects.create_user(**data)
        transaction.on_commit(
            lambda: send_welcome_email.delay(user.pk), robust=True
        )
        return user

    @staticmethod
    def update_profile(user: User, data: dict[str, Any]) -> User:
        """Update the profile and drop the cached language."""
        for field, value in data.items():
            setattr(user, field, value)
        user.save()
        PreferredLanguageCache.delete(user_id=user.pk)
        return user

    @staticmethod
    def delete_account(user: User) -> None:
        """Deactivate and soft delete the account, then notify the owner."""
        email: str = user.email
        full_name: str = user.full_name
        language: str = user.preferred_language

        user.is_active = False
        user.save(update_fields=["is_active"])
        user.delete()
        PreferredLanguageCache.delete(user_id=user.pk)

        transaction.on_commit(
            lambda: send_account_deleted_email.delay(
                email, full_name, language
            ),
            robust=True,
        )
