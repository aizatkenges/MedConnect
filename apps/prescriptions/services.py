from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apps.appointments.models import Appointment
from apps.users.exceptions import BusinessRuleError

from .caches import ActiveMedicationCategoriesCacheAccessor
from .models import (
    MAX_MEDICATIONS_PER_PRESCRIPTION,
    Medication,
    MedicationCategory,
    Prescription,
)
from .serializers import (
    MedicationCategorySerializer,
    MedicationSerializer,
    PrescriptionSerializer,
)
from .tasks import (
    send_medication_added_email,
    send_prescription_created_email,
)


class PrescriptionService:
    """Business rules for creating prescriptions."""

    @staticmethod
    def create(serializer: PrescriptionSerializer) -> Prescription:
        """Create a prescription and queue the email for the patient."""
        appointment = serializer.validated_data["appointment"]

        if appointment.status == Appointment.Status.CANCELLED:
            raise BusinessRuleError(
                _(
                    "A prescription cannot be issued "
                    "for a cancelled appointment."
                )
            )

        prescription = serializer.save()
        transaction.on_commit(
            lambda: send_prescription_created_email.delay(prescription.id)
        )
        return prescription


class MedicationService:
    """Business rules for adding medications to prescriptions."""

    @staticmethod
    def add(serializer: MedicationSerializer) -> Medication:
        """Add a medication and queue the email for the patient."""
        prescription = serializer.validated_data["prescription"]

        if (
            prescription.medications.count()
            >= MAX_MEDICATIONS_PER_PRESCRIPTION
        ):
            raise BusinessRuleError(
                _(
                    "A prescription cannot contain more than "
                    "%(limit)d medications."
                )
                % {"limit": MAX_MEDICATIONS_PER_PRESCRIPTION}
            )

        medication = serializer.save()
        transaction.on_commit(
            lambda: send_medication_added_email.delay(medication.id)
        )
        return medication


class MedicationCategoryService:
    """Keeps the active categories cache in sync with the database."""

    @staticmethod
    def create(
        serializer: MedicationCategorySerializer,
    ) -> MedicationCategory:
        """Create a category and clear the cache."""
        category = serializer.save()
        ActiveMedicationCategoriesCacheAccessor.delete()
        return category

    @staticmethod
    def update(
        serializer: MedicationCategorySerializer,
    ) -> MedicationCategory:
        """Update a category and clear the cache."""
        category = serializer.save()
        ActiveMedicationCategoriesCacheAccessor.delete()
        return category

    @staticmethod
    def delete(instance: MedicationCategory) -> None:
        """Delete a category and clear the cache."""
        instance.delete()
        ActiveMedicationCategoriesCacheAccessor.delete()
