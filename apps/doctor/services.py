"""Business layer of the doctor app."""

from django.db import transaction
from rest_framework.serializers import BaseSerializer

from .models import DoctorSchedule
from .tasks import notify_schedule_changed


class ScheduleService:
    """Save working hours and tell the doctor about the change."""

    @staticmethod
    def _notify(doctor_id: int) -> None:
        """Queue the e-mail only after the transaction is saved."""
        transaction.on_commit(lambda: notify_schedule_changed.delay(doctor_id))

    @classmethod
    @transaction.atomic
    def save(cls, serializer: BaseSerializer) -> DoctorSchedule:
        """Create or update the hours, then queue the e-mail."""
        old_doctor_id = getattr(serializer.instance, "doctor_id", None)
        schedule = serializer.save()
        cls._notify(schedule.doctor_id)
        if old_doctor_id and old_doctor_id != schedule.doctor_id:
            cls._notify(old_doctor_id)
        return schedule

    @classmethod
    @transaction.atomic
    def delete(cls, schedule: DoctorSchedule) -> None:
        """Delete the hours, then queue the e-mail."""
        doctor_id = schedule.doctor_id
        schedule.delete()
        cls._notify(doctor_id)
