from typing import Any

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Appointment
from .services import invalidate_slots_cache


@receiver([post_save, post_delete], sender=Appointment)
def clear_slots_cache(
    sender: type[Appointment],
    instance: Appointment,
    **kwargs: Any,
) -> None:
    """Free slots change whenever an appointment is saved or deleted."""
    invalidate_slots_cache(instance.doctor_id, instance.date)
