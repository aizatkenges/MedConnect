"""Reusable ViewSet behaviour of the appointments app."""

from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import ValidationError

from apps.users.decorators import rate_limit

from .models import Appointment
from .serializers import AppointmentSerializer
from .tasks import send_appointment_status_email, status_label

ALLOWED_TRANSITIONS: dict[str, tuple[Any, ...]] = {
    "confirm": (Appointment.Status.PENDING,),
    "complete": (Appointment.Status.CONFIRMED,),
    "cancel": (Appointment.Status.PENDING, Appointment.Status.CONFIRMED),
}


class StatusActionMixin:
    """Adds the confirm, complete and cancel actions to a ViewSet.

    All three actions work the same way: check that the transition is
    allowed, change the status and send the e-mail after the commit.
    """

    def change_status(self, transition: str) -> Response:
        """Apply a status transition if it is allowed from the current one."""
        appointment = self.get_object()

        if appointment.status not in ALLOWED_TRANSITIONS[transition]:
            raise ValidationError(
                _(
                    "This action is not allowed for an appointment "
                    "with status '%(status)s'."
                )
                % {"status": status_label(appointment.status)}
            )

        getattr(appointment, transition)()
        transaction.on_commit(
            lambda: send_appointment_status_email.delay(appointment.pk)
        )
        # load again, so the annotated fields match the new status
        appointment = self.get_queryset().get(pk=appointment.pk)
        return Response(AppointmentSerializer(appointment).data)

    @action(
        methods=("POST",),
        detail=True,
        url_path="confirm",
        url_name="confirm",
    )
    @rate_limit(scope="user", requests=30, period="minute")
    def confirm(self, request: Request, pk: str | None = None) -> Response:
        """Doctor confirms a pending appointment."""
        return self.change_status("confirm")

    @action(
        methods=("POST",),
        detail=True,
        url_path="complete",
        url_name="complete",
    )
    @rate_limit(scope="user", requests=30, period="minute")
    def complete(self, request: Request, pk: str | None = None) -> Response:
        """Doctor marks a confirmed appointment as completed."""
        return self.change_status("complete")

    @action(
        methods=("POST",),
        detail=True,
        url_path="cancel",
        url_name="cancel",
    )
    @rate_limit(scope="user", requests=30, period="minute")
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        """Patient or doctor cancels an active appointment."""
        return self.change_status("cancel")
