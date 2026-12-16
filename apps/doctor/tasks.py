"""Celery tasks of the doctor app."""

from datetime import date, timedelta
from typing import Any

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Count, Prefetch, Q
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.appointments.models import Appointment

from .models import DoctorProfile, DoctorSchedule, weekday_order

TASK_OPTIONS: dict[str, Any] = {
    "autoretry_for": (Exception,),
    "retry_backoff": True,
    "retry_kwargs": {"max_retries": 3},
}
DAYS_IN_WEEK = 7


def _language(user: Any) -> str:
    """Return the user's saved language or the project default."""
    return getattr(user, "preferred_language", None) or settings.LANGUAGE_CODE


def _schedule_lines(schedules: list[DoctorSchedule]) -> str:
    """Return the working hours as text lines (use inside override)."""
    if not schedules:
        return _("No working hours.")
    return "\n".join(
        f"{schedule.get_day_of_week_display()}: "
        f"{schedule.start_time:%H:%M}-{schedule.end_time:%H:%M}"
        for schedule in schedules
    )


def _with_schedules() -> Any:
    """Doctors with their user and sorted hours, loaded in two queries."""
    return DoctorProfile.objects.select_related("user").prefetch_related(
        Prefetch(
            "schedules",
            queryset=DoctorSchedule.objects.order_by(
                weekday_order(), "start_time"
            ),
        )
    )


@shared_task(**TASK_OPTIONS)
def notify_schedule_changed(doctor_id: int) -> bool:
    """Send the doctor their new working hours after a change."""
    doctor = _with_schedules().filter(pk=doctor_id).first()
    if doctor is None:
        return False

    user = doctor.user
    with translation.override(_language(user)):
        subject = _("Your working hours were changed")
        message = _(
            "Hello %(name)s,\n\n"
            "Your working hours in MedConnect are now:\n%(hours)s"
        ) % {
            "name": user.first_name,
            "hours": _schedule_lines(list(doctor.schedules.all())),
        }

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    return True


def _next_week(today: date) -> tuple[date, date]:
    """Return the Monday and the Sunday of the next week."""
    monday = today + timedelta(days=DAYS_IN_WEEK - today.weekday())
    return monday, monday + timedelta(days=DAYS_IN_WEEK - 1)


@shared_task(**TASK_OPTIONS)
def send_weekly_schedule_summaries() -> int:
    """Send every active doctor next week's hours and booked visits.

    The doctors, their hours and the number of booked visits are loaded
    with two queries, not one query per doctor.
    """
    start, end = _next_week(timezone.localdate())
    doctors = (
        _with_schedules()
        .filter(user__is_active=True)
        .annotate(
            booked_visits=Count(
                "appointments",
                filter=Q(
                    appointments__date__range=(start, end),
                    appointments__status__in=Appointment.ACTIVE_STATUSES,
                ),
            )
        )
    )

    sent = 0
    for doctor in doctors:
        user = doctor.user
        with translation.override(_language(user)):
            subject = _("Your schedule for next week")
            message = _(
                "Hello %(name)s,\n\n"
                "Week: %(start)s - %(end)s\n"
                "Booked visits: %(visits)s\n\n"
                "Working hours:\n%(hours)s"
            ) % {
                "name": user.first_name,
                "start": start.strftime("%d.%m.%Y"),
                "end": end.strftime("%d.%m.%Y"),
                "visits": doctor.booked_visits,
                "hours": _schedule_lines(list(doctor.schedules.all())),
            }
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        sent += 1
    return sent
