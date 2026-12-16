"""Signals of the doctor app."""

from typing import Any

from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .caches import SpecializationListCache
from .models import Specialization


@receiver([post_save, post_delete], sender=Specialization)
def clear_specialization_cache(
    sender: type[Specialization],
    instance: Specialization,
    **kwargs: Any,
) -> None:
    """Clear the cached list after any change, also from the admin."""
    SpecializationListCache.delete()
    transaction.on_commit(SpecializationListCache.delete)
