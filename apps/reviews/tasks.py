"""Background tasks for the reviews application."""

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Avg, Count
from django.utils import translation
from django.utils.translation import gettext as _

from apps.doctor.models import DoctorProfile

from .models import Review


@shared_task
def calculate_weekly_doctor_ratings() -> int:
    """Calculate average review ratings for all doctors."""
    doctors = DoctorProfile.objects.all()
    updated_count = 0

    for doctor in doctors:
        reviews = Review.objects.filter(
            appointment__doctor=doctor,
        )

        result = reviews.aggregate(
            average_rating=Avg("rating"),
            reviews_count=Count("id"),
        )

        average = result["average_rating"] or 0
        reviews_count = result["reviews_count"]

        print(
            f"Doctor ID: {doctor.pk} | "
            f"Average rating: {average:.2f} | "
            f"Reviews: {reviews_count}"
        )

        updated_count += 1

    return updated_count


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_review_notification(review_id: int) -> bool:
    """Notify a doctor when a patient submits a review."""
    try:
        review = Review.objects.select_related(
            "appointment__doctor__user",
        ).get(id=review_id)
    except Review.DoesNotExist:
        return False

    doctor = review.appointment.doctor
    doctor_user = doctor.user

    language = (
        getattr(doctor_user, "preferred_language", None)
        or settings.LANGUAGE_CODE
    )

    with translation.override(language):
        subject = _("You received a new review")
        message = _(
            "Hello %(doctor_name)s,\n\n"
            "A patient has submitted a new review.\n\n"
            "Rating: %(rating)s/5\n"
            "Comment: %(comment)s"
        ) % {
            "doctor_name": doctor_user.first_name,
            "rating": review.rating,
            "comment": review.comment or _("No comment"),
        }

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[doctor_user.email],
        fail_silently=False,
    )

    return True
