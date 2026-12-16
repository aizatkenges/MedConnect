"""Background tasks for the reviews application."""

from datetime import timedelta
from typing import Any

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Avg, Count, Q
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.doctor.models import DoctorProfile

from .models import Review

RATING_PERIOD_DAYS = 7


def _language(user: Any) -> str:
    """Return the user's saved language or the project default."""
    return getattr(user, "preferred_language", None) or settings.LANGUAGE_CODE


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def calculate_weekly_doctor_ratings() -> int:
    """Send every doctor with new reviews their rating for the last week.

    The average and the number of reviews are counted by the database in
    one query for all doctors, not one query per doctor.
    Returns the number of e-mails sent.
    """
    week_ago = timezone.now() - timedelta(days=RATING_PERIOD_DAYS)
    last_week = Q(appointments__reviews__created_at__gte=week_ago)
    doctors = (
        DoctorProfile.objects.select_related("user")
        .annotate(
            week_average=Avg(
                "appointments__reviews__rating", filter=last_week
            ),
            week_reviews=Count("appointments__reviews", filter=last_week),
            total_average=Avg("appointments__reviews__rating"),
        )
        .filter(week_reviews__gt=0, user__is_active=True)
    )

    sent = 0
    for doctor in doctors:
        user = doctor.user
        with translation.override(_language(user)):
            subject = _("Your weekly rating")
            message = _(
                "Hello %(name)s,\n\n"
                "New reviews this week: %(count)s\n"
                "Average rating this week: %(week)s/5\n"
                "Average rating in total: %(total)s/5"
            ) % {
                "name": user.first_name,
                "count": doctor.week_reviews,
                "week": f"{doctor.week_average:.2f}",
                "total": f"{doctor.total_average:.2f}",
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

    with translation.override(_language(doctor_user)):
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
