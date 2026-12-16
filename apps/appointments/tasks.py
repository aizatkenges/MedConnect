from datetime import timedelta
from typing import Any

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from .models import Appointment

TASK_OPTIONS: dict[str, Any] = {
    "autoretry_for": (Exception,),
    "retry_backoff": True,
    "retry_kwargs": {"max_retries": 3},
}


def _full_name(user: Any) -> str:
    return f"{user.first_name} {user.last_name}".strip()


def _language(user: Any) -> str:
    """Return the user's saved language or the project default."""
    return getattr(user, "preferred_language", None) or settings.LANGUAGE_CODE


def _send(user: Any, subject: str, message: str) -> None:
    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def status_label(status: str) -> str:
    """Return the translated status name (use inside override)."""
    labels = {
        Appointment.Status.PENDING: _("pending"),
        Appointment.Status.CONFIRMED: _("confirmed"),
        Appointment.Status.COMPLETED: _("completed"),
        Appointment.Status.CANCELLED: _("cancelled"),
    }
    return labels[status]


def _details(appointment: Appointment) -> str:
    """Appointment details shown in the emails."""
    return _(
        "Doctor: %(doctor)s\n"
        "Date: %(date)s\n"
        "Time: %(time)s"
    ) % {
        "doctor": str(appointment.doctor),
        "date": appointment.date.strftime("%d.%m.%Y"),
        "time": appointment.time.strftime("%H:%M"),
    }


@shared_task(**TASK_OPTIONS)
def notify_doctor_new_appointment(appointment_id: int) -> bool:
    """Tell a doctor that a patient has booked an appointment."""
    try:
        appointment = Appointment.objects.select_related(
            "patient", "doctor__user"
        ).get(pk=appointment_id)
    except Appointment.DoesNotExist:
        return False

    doctor_user = appointment.doctor.user

    with translation.override(_language(doctor_user)):
        subject = _("New appointment request")
        message = _(
            "Hello %(doctor_name)s,\n\n"
            "%(patient_name)s has booked an appointment with you.\n\n"
            "Date: %(date)s\n"
            "Time: %(time)s\n"
            "Reason: %(reason)s"
        ) % {
            "doctor_name": _full_name(doctor_user),
            "patient_name": _full_name(appointment.patient),
            "date": appointment.date.strftime("%d.%m.%Y"),
            "time": appointment.time.strftime("%H:%M"),
            "reason": appointment.reason,
        }

    _send(doctor_user, subject, message)
    return True


@shared_task(**TASK_OPTIONS)
def send_appointment_status_email(appointment_id: int) -> bool:
    """Tell a patient that the status of their appointment has changed."""
    try:
        appointment = Appointment.objects.select_related(
            "patient", "doctor__user"
        ).get(pk=appointment_id)
    except Appointment.DoesNotExist:
        return False

    patient = appointment.patient

    with translation.override(_language(patient)):
        subject = _("Your appointment status has changed")
        message = _(
            "Hello %(patient_name)s,\n\n"
            "Your appointment is now %(status)s.\n\n"
            "%(details)s"
        ) % {
            "patient_name": _full_name(patient),
            "status": status_label(appointment.status),
            "details": _details(appointment),
        }

    _send(patient, subject, message)
    return True


@shared_task(**TASK_OPTIONS)
def send_appointment_reminders() -> int:
    """Remind patients about their confirmed appointments tomorrow."""
    tomorrow = timezone.localdate() + timedelta(days=1)
    appointments = Appointment.objects.select_related(
        "patient", "doctor__user"
    ).filter(date=tomorrow, status=Appointment.Status.CONFIRMED)

    sent_count = 0

    for appointment in appointments:
        # This key prevents duplicate reminders for the same appointment.
        cache_key = (
            f"appointments:reminder:{appointment.pk}:{tomorrow.isoformat()}"
        )
        if not cache.add(cache_key, True, timeout=60 * 60 * 48):
            continue

        patient = appointment.patient

        try:
            with translation.override(_language(patient)):
                subject = _("Appointment reminder")
                message = _(
                    "Hello %(patient_name)s,\n\n"
                    "Reminder: you have an appointment tomorrow.\n\n"
                    "%(details)s"
                ) % {
                    "patient_name": _full_name(patient),
                    "details": _details(appointment),
                }
            _send(patient, subject, message)
        except Exception:
            # Allow a retry if sending failed.
            cache.delete(cache_key)
            raise

        sent_count += 1

    return sent_count
