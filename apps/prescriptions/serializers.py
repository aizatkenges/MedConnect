from rest_framework.serializers import ModelSerializer, ValidationError

from .models import Medication, MedicationCategory, Prescription

class PrescriptionSerializer(ModelSerializer):
    """Converts Prescription objects to and from API data."""
    class Meta:
        model = Prescription
        fields = (
            "id",
            "appointment",
            "diagnosis",
            "notes",
            "created_at",
        )
        read_only_fields = (
            "id",
            "created_at",
        )

    def validate_appointment(self, appointment):
        """Do not allow changing the appointment after creation"""
        if (
            self.instance is not None
            and appointment != self.instance.appointment
        ):
            raise ValidationError(
                "The appointment of a prescription cannot be changed."
            )
        return appointment

class MedicationCategorySerializer(ModelSerializer):
    """Converts MedicationCategory objects to and from API data"""

    class Meta:
        model = MedicationCategory
        fields = (
            "id",
            "name",
            "description",
            "is_active",
        )
        read_only_fields = ("id",)


class MedicationSerializer(ModelSerializer):
    """Converts Medication objects to and from API data"""

    class Meta:
        model = Medication
        fields = (
            "id",
            "prescription",
            "category",
            "name",
            "dosage",
            "frequency",
            "duration_days",
            "instructions",
        )
        read_only_fields = ("id",)

    def validate_duration_days(self,  duration_days):
        """Medication must be prescribed for at least one day"""

        if duration_days < 1 :
            raise ValidationError(
                "Duration must be at least one day."
            )
        return duration_days

    def validate_category(self, category):
        """Do not assign an inactive category to a medication"""

        if category is None:
            return category

        category_is_unchanged = (
            self.instance is not None
            and self.instance.category_id == category.id
        )

        if not category.is_active and not category_is_unchanged:
            raise ValidationError(
                "An inactive category cannot be assigned to a medication"
            )
        return category