"""Celery tasks of the users app."""

from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import CharField, Value
from django.db.models.functions import Cast, Concat
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.users.models import (
    ANONYMIZED_EMAIL_DOMAIN,
    DELETED_USER_RETENTION_DAYS,
    User,
)

RETRY_OPTIONS: dict[str, object] = {
    "autoretry_for": (Exception,),
    "retry_backoff": True,
    "retry_kwargs": {"max_retries": 3},
}


@shared_task(**RETRY_OPTIONS)
def send_welcome_email(user_id: int) -> bool:
    """Send the welcome email in the preferred language of the user."""
    user: User | None = User.objects.filter(pk=user_id).first()
    if user is None:
        return False

    with translation.override(user.preferred_language):
        subject: str = _("Welcome to MedConnect")
        message: str = _(
            "Hello %(name)s,\n\n"
            "Your MedConnect account was created. "
            "Now you can book appointments with doctors."
        ) % {"name": user.full_name}

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )
    return True


@shared_task(**RETRY_OPTIONS)
def send_account_deleted_email(
    email: str,
    full_name: str,
    language: str,
) -> bool:
    """Confirm to the person that the account was deleted.

    The user is already soft deleted when the task starts, so the data
    for the email is passed as arguments and not loaded from the table.
    """
    with translation.override(language):
        subject: str = _("Your MedConnect account was deleted")
        message: str = _(
            "Hello %(name)s,\n\n"
            "Your MedConnect account was deleted. Your personal data "
            "will be erased in %(days)d days."
        ) % {"name": full_name, "days": DELETED_USER_RETENTION_DAYS}

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
    )
    return True


@shared_task
def anonymize_deleted_users() -> int:
    """Erase personal data of the users deleted a long time ago.

    The rows stay in the table, because appointments and prescriptions
    refer to them, but the name, phone and email are removed and the
    password stops working. Returns the number of anonymized users.
    """
    border = timezone.now() - timedelta(days=DELETED_USER_RETENTION_DAYS)
    queryset = User.all_objects.filter(
        deleted_at__isnull=False,
        deleted_at__lt=border,
    ).exclude(email__endswith=ANONYMIZED_EMAIL_DOMAIN)

    return queryset.update(
        email=Concat(
            Value("deleted-"),
            Cast("id", output_field=CharField()),
            Value(ANONYMIZED_EMAIL_DOMAIN),
        ),
        first_name="",
        last_name="",
        phone="",
        password="!",
        is_active=False,
    )
