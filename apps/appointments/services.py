import time as time_module
from datetime import date, datetime, time, timedelta

from django.core.cache import cache
from django.db.models.functions import Lower, Trim

from apps.doctor.models import DoctorProfile, DoctorSchedule

from .models import Appointment

SLOT_MINUTES = 30
SLOTS_CACHE_TTL = 60  # seconds


def _now() -> datetime:
    """Current local time (a separate function, so tests can replace it)."""
    return datetime.now()


def _version_key(doctor_id: int) -> str:
    return f"appointments:slots-version:{doctor_id}"


def _slots_cache_key(doctor_id: int, day: date) -> str:
    version = cache.get(_version_key(doctor_id), 0)
    return f"appointments:slots:{doctor_id}:{version}:{day.isoformat()}"


def invalidate_slots_cache(doctor_id: int, day: date) -> None:
    """Drop cached slots of a doctor for one date."""
    cache.delete(_slots_cache_key(doctor_id, day))


def invalidate_doctor_slots(doctor_id: int) -> None:
    """Drop cached slots of a doctor for all dates.

    The cache key contains a version number of the doctor. A new version
    makes all old keys unreachable, they expire by their own TTL.
    """
    cache.set(_version_key(doctor_id), time_module.time_ns(), timeout=None)


def get_schedule_slots(doctor: DoctorProfile, day: date) -> list[time]:
    """Return all slots of the doctor's working hours on a date.

    The slots are cut from the schedule of the weekday in steps of
    SLOT_MINUTES. A slot must fit completely into the working hours.
    """
    weekday = day.strftime("%A").lower()
    schedules = DoctorSchedule.objects.annotate(
        weekday=Lower(Trim("day_of_week"))
    ).filter(doctor=doctor, weekday=weekday)

    step = timedelta(minutes=SLOT_MINUTES)
    slots: set[time] = set()
    for schedule in schedules:
        current = datetime.combine(day, schedule.start_time)
        end = datetime.combine(day, schedule.end_time)
        while current + step <= end:
            slots.add(current.time())
            current += step
    return sorted(slots)


def get_taken_times(
    doctor: DoctorProfile,
    day: date,
    exclude_pk: int | None = None,
) -> set[time]:
    """Return times of active (not cancelled) appointments of a doctor."""
    taken = Appointment.objects.filter(doctor=doctor, date=day).exclude(
        status=Appointment.Status.CANCELLED
    )
    if exclude_pk is not None:
        taken = taken.exclude(pk=exclude_pk)
    return set(taken.values_list("time", flat=True))


def is_in_past(day: date, slot: time) -> bool:
    """Return True if the slot has already started."""
    return datetime.combine(day, slot) <= _now()


def get_available_slots(doctor: DoctorProfile, day: date) -> list[time]:
    """Return free time slots of a doctor on a given date.

    Uses the same rules as the booking validation: the slot is on the
    schedule grid, is not in the past and is not taken.
    The result is cached in Redis for SLOTS_CACHE_TTL seconds.
    """
    cache_key = _slots_cache_key(doctor.pk, day)
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    taken = get_taken_times(doctor, day)
    slots = [
        slot
        for slot in get_schedule_slots(doctor, day)
        if slot not in taken and not is_in_past(day, slot)
    ]
    cache.set(cache_key, slots, timeout=SLOTS_CACHE_TTL)
    return slots