from django.db import models

MEDICATION_CATEGORY_NAME_MAX_LENGTH = 50
MEDICATION_NAME_MAX_LENGTH = 50
MEDICATION_DOSAGE_MAX_LENGTH = 50
MEDICATION_FREQUENCY_MAX_LENGTH = 50

class Prescription(models.Model):
    # Each appointment can have at most one prescription.
    appointment = models.OneToOneField("appointments.Appointment", on_delete=models.CASCADE, related_name="prescription")
    diagnosis = models.TextField()
    notes = models.TextField(blank=True) # The doctor can leave this empty.
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at"]
        verbose_name = "prescription"
        verbose_name_plural = "prescriptions"

    def __str__(self) -> str:
        return f"Prescription {self.pk}"

class MedicationCategory(models.Model):
    # A category can be shared by many medications.
    name = models.CharField(
        max_length=MEDICATION_CATEGORY_NAME_MAX_LENGTH,
        unique=True,
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "medication category"
        verbose_name_plural = "medication categories"

    def __str__(self) -> str:
        return self.name
    
class Medication(models.Model):
    # Each medication belongs to one prescription.
    prescription = models.ForeignKey(
        Prescription,
        on_delete=models.CASCADE,
        related_name="medications",
    )
    # A medication can have a category, but it is not required.
    category = models.ForeignKey(
        MedicationCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="medications",
    )
    name = models.CharField(max_length=MEDICATION_NAME_MAX_LENGTH)
    dosage = models.CharField(max_length=MEDICATION_DOSAGE_MAX_LENGTH)
    frequency = models.CharField(max_length=MEDICATION_FREQUENCY_MAX_LENGTH)
    duration_days = models.PositiveIntegerField()
    instructions = models.TextField(blank=True) # Optional extra directions.

    class Meta:
        ordering = ["name"]
        verbose_name = "medication"
        verbose_name_plural = "medications"

    def __str__(self) -> str:
        return self.name
