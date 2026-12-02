from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone

from .models import Medication, Prescription

@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)

def send_prescription_created_email(
    prescription_id: int,
) -> bool:
    """Notify a patient when a presription is created"""

    try:
        prescription =  (
            Prescription.objects.select_related(
                "appointment__patient",
                "appointment__doctor__user",
            )
            .get(id=prescription_id)
        )
    except Prescription.DoesNotExist:
        return False

    patient = prescription.appointment.patient
    doctor_user = prescription.appointment.doctor.user

    patient_name = (
        f"{patient.first_name}{patient.last_name}"
    ).strip()

    doctor_name = (
        f"doctor_user.first_name {doctor_user.last_name}"
    ).strip()

    send_mail(
        subject="A new prescription has been created",
        message=(
            f"Hello {patient_name}, \n\n"
            f"Dr. {doctor_name} created a new prescription "
            f"for your appointment. \n\n"
            f"Diagnosis: {prescription.diagnosis}\n"
        ),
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

def send_medication_added_email(
    medication_id: int,
) -> bool:
    """Notify a patient when medication is added. """

    try:
        medication = (
            Medication.objects.select_related(
                "prescription__appointment__patient",
            )
            .get(id=medication_id)
        )
    except Medication.DoesNotExist:
        return False

    patient = medication.prescription.appointment.patient

    patient_name = (
        f"{patient.first_name} {patient.last_name}"
    ).strip()

    send_mail(
        subject="Medication added to your prescription",
        message=(
            f"Hello {patient_name}, \n\n"
            f"A medication was added to your prescription. \n\n"
            f"Medication: {medication.name} \n"
            f"Dosage: {medication.dosage} \n"
            f"Frequency: {medication.frequency}\n"
            f"Duration: {medication.duration_days} days\n"
            f"Instructions:"
            f"{medication.instructions or 'No extra instructions'}\n"
        ),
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

        start_date = timezone.localdate(
            prescription.created_at,
        )
        end_date = start_date + timedelta(
            days=medication.duration_days,
        )

        course_is_active = start_date <= today < end_date

        if not course_is_active:
            continue

        # This key prevents duplicate reminders on the same day.

        cache_key = (
            f"prescriptions:dayly-reminder:"
            f"{medication.id}: {today.isoformat()}"
        )

        reminder_is_new = cache.add(
            cache_key,
            True,
            timeout=60 * 60 * 48,
        )

        if not reminder_is_new:
            continue

        patient_name = (
            f"{patient.first_name} {patient.last_name}"
        ).strip()

        try:
            send_mail(
                subject="Daily medication reminder",
                message=(
                    f"Hello {patient_name}, \n\n"
                    f"Remember to take {medication.name} \n\n"
                    f"Dosage: {medication.dosage} \n"
                    f"Frequency: {medication.frequency}\n"
                    f"Duration: {medication.duration_days} days\n"
                    f"Instructions:"
                    f"{medication.instructions or 'No extra instructions'}\n"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[patient.email],
                fail_silently=False,
            )
        except Exception:
            # Alloq a retry if sending failed.
            cache.delete(cache_key)
            raise
        sent_count += 1
    return sent_count
            
