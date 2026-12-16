from django.utils.translation import gettext as _
from rest_framework.serializers import (
    IntegerField,
    ModelSerializer,
    ValidationError,
)

from apps.appointments.models import Appointment
from apps.users.models import Role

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

    def validate_appointment(self, appointment: Appointment) -> Appointment:
        """Do not allow changing the appointment after creation."""
        if (
            self.instance is not None
            and appointment != self.instance.appointment
        ):
            raise ValidationError(
                _("The appointment of a prescription cannot be changed.")
            )
        request = self.context.get("request")

        if request is not None:
            user = request.user

            is_other_doctor = (
                user.role == Role.DOCTOR
                and appointment.doctor.user_id != user.id
            )
            if is_other_doctor:
                raise ValidationError(
                    _(
                        "A doctor can create prescriptions "
                        "only for their appointments"
                    )
                )
        return appointment


class MedicationCategorySerializer(ModelSerializer):
    """Converts MedicationCategory objects to and from API data."""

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
    """Converts Medication objects to and from API data."""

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

    def validate_duration_days(self, duration_days: int) -> int:
        """Medication must be prescribed for at least one day."""
        if duration_days < 1:
            raise ValidationError(_("Duration must be at least one day."))
        return duration_days

    def validate_category(
        self, category: MedicationCategory | None
    ) -> MedicationCategory | None:
        """Do not assign an inactive category to a medication."""
        if category is None:
            return category

        category_is_unchanged = (
            self.instance is not None
            and self.instance.category_id == category.id
        )

        if not category.is_active and not category_is_unchanged:
            raise ValidationError(
                _("An inactive category cannot be assigned to a medication")
            )
        return category

    def validate_prescription(
        self, prescription: Prescription
    ) -> Prescription:
        """Allow a doctor to use prescriptions from their appointments."""
        request = self.context.get("request")

        if (
            self.instance is not None
            and prescription != self.instance.prescription
        ):
            raise ValidationError(
                _("The prescription of a medication cannot be changed")
            )

        if request is not None:
            user = request.user
            appointment = prescription.appointment

            is_other_doctor = (
                user.role == Role.DOCTOR
                and appointment.doctor.user_id != user.id
            )
            if is_other_doctor:
                raise ValidationError(
                    _(
                        "A doctor can add medications "
                        "only to their prescriptions"
                    )
                )
        return prescription


class MedicationCategoryReadSerializer(ModelSerializer):
    """Return medication category data for read requests."""

    class Meta(MedicationCategorySerializer.Meta):
        read_only_fields = MedicationCategorySerializer.Meta.fields


class MedicationReadSerializer(ModelSerializer):
    """Return medication data with the nested category object."""

    category = MedicationCategoryReadSerializer(read_only=True)

    class Meta(MedicationSerializer.Meta):
        read_only_fields = MedicationSerializer.Meta.fields


class PrescriptionReadSerializer(ModelSerializer):
    """Return prescription with its medications and medication count."""

    medications = MedicationReadSerializer(many=True, read_only=True)
    medications_count = IntegerField(read_only=True)

    class Meta(PrescriptionSerializer.Meta):
        fields = PrescriptionSerializer.Meta.fields + (
            "medications",
            "medications_count",
        )
        read_only_fields = fields
