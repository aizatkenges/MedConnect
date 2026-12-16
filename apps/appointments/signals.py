from typing import Any

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.doctor.models import DoctorSchedule

from .models import Appointment
from .services import invalidate_doctor_slots, invalidate_slots_cache


def _invalidate(doctor_id: int, day: Any) -> None:
    """Clear the cache now and once more after the transaction commit.

    The second call matters: another request can fill the cache with old
    data between the first call and the commit.
    """
    invalidate_slots_cache(doctor_id, day)
    transaction.on_commit(lambda: invalidate_slots_cache(doctor_id, day))


@receiver(pre_save, sender=Appointment)
def remember_old_slot(
    sender: type[Appointment],
    instance: Appointment,
    **kwargs: Any,
) -> None:
    """Remember where the appointment was, if it is moved to another slot."""
    instance._old_slot = None
    if instance.pk:
        instance._old_slot = (
            Appointment.objects.filter(pk=instance.pk)
            .values_list("doctor_id", "date")
            .first()
        )


@receiver([post_save, post_delete], sender=Appointment)
def clear_slots_cache(
    sender: type[Appointment],
    instance: Appointment,
    **kwargs: Any,
) -> None:
    """Free slots change whenever an appointment is saved or deleted.

    When an appointment is moved, both the old and the new date change.
    """
    _invalidate(instance.doctor_id, instance.date)
    old_slot = getattr(instance, "_old_slot", None)
    if old_slot and old_slot != (instance.doctor_id, instance.date):
        _invalidate(*old_slot)


@receiver([post_save, post_delete], sender=DoctorSchedule)
def clear_doctor_slots_cache(
    sender: type[DoctorSchedule],
    instance: DoctorSchedule,
    **kwargs: Any,
) -> None:
    """Clear the slots of all dates when the working schedule changes."""
    invalidate_doctor_slots(instance.doctor_id)
    transaction.on_commit(lambda: invalidate_doctor_slots(instance.doctor_id))
