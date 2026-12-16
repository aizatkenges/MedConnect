from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.users.models import Role

STATUS_MAX_LENGTH = 20
"""Longest allowed value of the status field."""

CANCELLED_STATUS = "cancelled"
"""Status value which frees the time slot of the doctor."""


class Appointment(models.Model):
    """Visit of a patient to a doctor at a given date and time.

    The life cycle is: pending -> confirmed -> completed, and an
    appointment can be cancelled while it is pending or confirmed.
    A cancelled appointment does not block the time slot.
    """

    class Status(models.TextChoices):
        """Status of the appointment."""

        PENDING = "pending", _("Pending")
        CONFIRMED = "confirmed", _("Confirmed")
        COMPLETED = "completed", _("Completed")
        CANCELLED = CANCELLED_STATUS, _("Cancelled")

    ACTIVE_STATUSES = (Status.PENDING, Status.CONFIRMED)
    """Statuses of the appointments which still take the time slot."""

    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="appointments",
        verbose_name=_("Patient"),
        help_text=_("User with the patient role who booked the visit."),
    )
    doctor = models.ForeignKey(
        "doctor.DoctorProfile",
        on_delete=models.CASCADE,
        related_name="appointments",
        verbose_name=_("Doctor"),
        help_text=_("Doctor who will receive the patient."),
    )
    date = models.DateField(
        verbose_name=_("Date"),
        help_text=_("Day of the visit."),
    )
    time = models.TimeField(
        verbose_name=_("Time"),
        help_text=_("Start time of the visit (30-minute slot)."),
    )
    reason = models.TextField(
        verbose_name=_("Reason"),
        help_text=_("Why the patient wants to see the doctor."),
    )
    status = models.CharField(
        max_length=STATUS_MAX_LENGTH,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name=_("Status"),
        help_text=_("Current stage of the appointment."),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created at"),
        help_text=_("Moment when the appointment was booked."),
    )

    class Meta:
        """Meta options of the Appointment model."""

        ordering = ["-date", "-time"]
        get_latest_by = "created_at"
        verbose_name = _("Appointment")
        verbose_name_plural = _("Appointments")
        indexes = [
            models.Index(
                fields=["doctor", "date"],
                name="appt_doctor_date_idx",
            ),
            models.Index(
                fields=["patient", "status"],
                name="appt_patient_status_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "date", "time"],
                condition=~Q(status=CANCELLED_STATUS),
                name="unique_active_doctor_slot",
            ),
        ]

    def __str__(self) -> str:
        """Return a short description of the appointment."""
        return (
            f"{_('Appointment')} #{self.pk}: "
            f"{self.date} {self.time} ({self.status})"
        )

    def clean(self) -> None:
        """Check that the booked user has the patient role."""
        super().clean()
        if self.patient_id and self.patient.role != Role.PATIENT:
            raise ValidationError(
                {"patient": _("Selected user is not a patient.")}
            )

    @property
    def is_active(self) -> bool:
        """True while the appointment is pending or confirmed."""
        return self.status in self.ACTIVE_STATUSES

    def confirm(self) -> None:
        """Mark the appointment as confirmed by the doctor."""
        self.status = self.Status.CONFIRMED
        self.save(update_fields=["status"])

    def complete(self) -> None:
        """Mark the appointment as completed after the visit."""
        self.status = self.Status.COMPLETED
        self.save(update_fields=["status"])

    def cancel(self) -> None:
        """Cancel the appointment and free the time slot."""
        self.status = self.Status.CANCELLED
        self.save(update_fields=["status"])
