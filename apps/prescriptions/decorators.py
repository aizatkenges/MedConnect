"""Rate limiting decorator, the same one is used in the users app."""

from apps.users.decorators import rate_limit

__all__ = ("rate_limit",)
