from datetime import date, datetime, time, timedelta

from django.core.cache import cache

from apps.doctor.models import DoctorProfile, DoctorSchedule

from .models import Appointment

SLOT_MINUTES = 30
SLOTS_CACHE_TTL = 60  # seconds


def _slots_cache_key(doctor_id: int, day: date) -> str:
    return f"appointments:slots:{doctor_id}:{day.isoformat()}"


def invalidate_slots_cache(doctor_id: int, day: date) -> None:
    """Drop cached slots of a doctor for one date."""
    cache.delete(_slots_cache_key(doctor_id, day))


def get_available_slots(doctor: DoctorProfile, day: date) -> list[time]:
    """Return free time slots of a doctor on a given date.

    Slots are cut from the doctor's schedule for that weekday, then
    already booked (non-cancelled) and past slots are removed.
    The result is cached in Redis for SLOTS_CACHE_TTL seconds.
    """
    cache_key = _slots_cache_key(doctor.pk, day)
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    weekday = day.strftime("%A").lower()
    schedules = [
        s for s in DoctorSchedule.objects.filter(doctor=doctor)
        if s.day_of_week.strip().lower() == weekday
    ]
    taken = set(
        Appointment.objects.filter(doctor=doctor, date=day)
        .exclude(status=Appointment.Status.CANCELLED)
        .values_list("time", flat=True)
    )

    step = timedelta(minutes=SLOT_MINUTES)
    now = datetime.now()
    slots: list[time] = []

    for schedule in schedules:
        current = datetime.combine(day, schedule.start_time)
        end = datetime.combine(day, schedule.end_time)
        while current + step <= end:
            if current > now and current.time() not in taken:
                slots.append(current.time())
            current += step

    slots.sort()
    cache.set(cache_key, slots, timeout=SLOTS_CACHE_TTL)
    return slots
