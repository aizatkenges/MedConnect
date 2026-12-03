from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from .models import Medication, Prescription


def _medication_details(medication: Medication) -> str:
    """Build the details shown in both medication emails."""
    days = medication.duration_days

    # Use the right wording for one day or several days.
    duration = ngettext(
        "%(days)d day",
        "%(days)d days",
        days,
    ) % {"days": days}

    return _(
        "Medication: %(name)s\n"
        "Dosage: %(dosage)s\n"
        "Frequency: %(frequency)s\n"
        "Duration: %(duration)s\n"
        "Instructions: %(instructions)s"
    ) % {
        "name": medication.name,
        "dosage": medication.dosage,
        "frequency": medication.frequency,
        "duration": duration,
        "instructions": (
            medication.instructions or _("No extra instructions")
        ),
    }


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_prescription_created_email(prescription_id: int) -> bool:
    """Notify a patient when a prescription is created."""
    try:
        prescription = Prescription.objects.select_related(
            "appointment__patient",
            "appointment__doctor__user",
        ).get(id=prescription_id)
    except Prescription.DoesNotExist:
        return False

    patient = prescription.appointment.patient
    doctor_user = prescription.appointment.doctor.user

    patient_name = f"{patient.first_name} {patient.last_name}".strip()
    doctor_name = f"{doctor_user.first_name} {doctor_user.last_name}".strip()

    # Use the patient's saved language or the project default.
    language = (
        getattr(patient, "preferred_language", None)
        or settings.LANGUAGE_CODE
    )

    # Build the subject and message in the patient's language.
    with translation.override(language):
        subject = _("A new prescription has been created")
        message = _(
            "Hello %(patient_name)s,\n\n"
            "Dr. %(doctor_name)s created a new prescription "
            "for your appointment.\n\n"
            "Diagnosis: %(diagnosis)s"
        ) % {
            "patient_name": patient_name,
            "doctor_name": doctor_name,
            "diagnosis": prescription.diagnosis,
        }

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[patient.email],
        fail_silently=False,
    )
    return True


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_medication_added_email(medication_id: int) -> bool:
    """Notify a patient when medication is added."""
    try:
        medication = Medication.objects.select_related(
            "prescription__appointment__patient",
        ).get(id=medication_id)
    except Medication.DoesNotExist:
        return False

    patient = medication.prescription.appointment.patient
    patient_name = f"{patient.first_name} {patient.last_name}".strip()
    language = (
        getattr(patient, "preferred_language", None)
        or settings.LANGUAGE_CODE
    )

    # Build the medication details while the patient's language is active.
    with translation.override(language):
        subject = _("Medication added to your prescription")
        message = _(
            "Hello %(patient_name)s,\n\n"
            "A medication was added to your prescription.\n\n"
            "%(details)s"
        ) % {
            "patient_name": patient_name,
            "details": _medication_details(medication),
        }

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[patient.email],
        fail_silently=False,
    )
    return True


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_daily_medication_reminders() -> int:
    """Send reminders for medication courses active today."""
    today = timezone.localdate()
    medications = Medication.objects.select_related(
        "prescription__appointment__patient",
    )
    sent_count = 0

    for medication in medications:
        prescription = medication.prescription
        patient = prescription.appointment.patient

        # Use the prescription date as the start of the course.
        start_date = timezone.localdate(prescription.created_at)
        end_date = start_date + timedelta(days=medication.duration_days)

        # Skip courses that have not started or have already ended.
        if not start_date <= today < end_date:
            continue

        # This key prevents duplicate reminders on the same day.
        cache_key = (
            f"prescriptions:dayly-reminder:"
            f"{medication.id}: {today.isoformat()}"
        )

        if not cache.add(cache_key, True, timeout=60 * 60 * 48):
            continue

        patient_name = f"{patient.first_name} {patient.last_name}".strip()
        language = (
            getattr(patient, "preferred_language", None)
            or settings.LANGUAGE_CODE
        )

        try:
            # Each patient can receive the reminder in a different language.
            with translation.override(language):
                subject = _("Daily medication reminder")
                message = _(
                    "Hello %(patient_name)s,\n\n"
                    "Remember to take your medication today.\n\n"
                    "%(details)s"
                ) % {
                    "patient_name": patient_name,
                    "details": _medication_details(medication),
                }

            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[patient.email],
                fail_silently=False,
            )
        except Exception:
            # Allow a retry if sending failed.
            cache.delete(cache_key)
            raise

        sent_count += 1

    return sent_count