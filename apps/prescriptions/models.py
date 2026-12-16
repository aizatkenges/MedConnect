from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

MEDICATION_CATEGORY_NAME_MAX_LENGTH = 50
MEDICATION_NAME_MAX_LENGTH = 50
MEDICATION_DOSAGE_MAX_LENGTH = 50
MEDICATION_FREQUENCY_MAX_LENGTH = 50
MAX_MEDICATIONS_PER_PRESCRIPTION = 10
MIN_DURATION_DAYS = 1


class Prescription(models.Model):
    """Medical prescription written by a doctor for one appointment."""

    # Each appointment can have at most one prescription.
    appointment = models.OneToOneField(
        "appointments.Appointment",
        on_delete=models.CASCADE,
        related_name="prescription",
        verbose_name=_("Appointment"),
    )
    diagnosis = models.TextField(
        verbose_name=_("Diagnosis"),
    )
    notes = models.TextField(
        blank=True,  # The doctor can leave this empty.
        verbose_name=_("Notes"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created at"),
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Prescription")
        verbose_name_plural = _("Prescriptions")
        indexes = [
            models.Index(
                fields=["created_at"],
                name="prescription_created_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{_('Prescription')} #{self.pk}"


class MedicationCategory(models.Model):
    """Group of medications, for example antibiotics or painkillers."""

    # A category can be shared by many medications.
    name = models.CharField(
        max_length=MEDICATION_CATEGORY_NAME_MAX_LENGTH,
        unique=True,
        verbose_name=_("Name"),
    )
    description = models.TextField(
        blank=True,
        verbose_name=_("Description"),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is active"),
    )

    class Meta:
        ordering = ["name"]
        verbose_name = _("Medication category")
        verbose_name_plural = _("Medication categories")

    def __str__(self) -> str:
        return self.name


class Medication(models.Model):
    """One medicine with dosage and course length inside a prescription."""

    # Each medication belongs to one prescription.
    prescription = models.ForeignKey(
        Prescription,
        on_delete=models.CASCADE,
        related_name="medications",
        verbose_name=_("Prescription"),
    )
    # A medication can have a category, but it is not required.
    category = models.ForeignKey(
        MedicationCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="medications",
        verbose_name=_("Category"),
    )
    name = models.CharField(
        max_length=MEDICATION_NAME_MAX_LENGTH,
        verbose_name=_("Name"),
    )
    dosage = models.CharField(
        max_length=MEDICATION_DOSAGE_MAX_LENGTH,
        verbose_name=_("Dosage"),
    )
    frequency = models.CharField(
        max_length=MEDICATION_FREQUENCY_MAX_LENGTH,
        verbose_name=_("Frequency"),
    )
    duration_days = models.PositiveIntegerField(
        validators=[MinValueValidator(MIN_DURATION_DAYS)],
        verbose_name=_("Duration in days"),
    )
    instructions = models.TextField(
        blank=True,  # Optional extra directions.
        verbose_name=_("Instructions"),
    )

    class Meta:
        ordering = ["name"]
        verbose_name = _("Medication")
        verbose_name_plural = _("Medications")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_days__gte=MIN_DURATION_DAYS),
                name="medication_duration_at_least_one_day",
            ),
        ]

    def __str__(self) -> str:
        return self.name
