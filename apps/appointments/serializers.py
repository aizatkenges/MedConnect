from datetime import date as date_type

from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _
from rest_framework.serializers import (
    BooleanField,
    DateField,
    IntegerField,
    ModelSerializer,
    PrimaryKeyRelatedField,
    Serializer,
    SerializerMethodField,
    ValidationError,
)

from apps.doctor.models import DoctorProfile, Specialization
from apps.users.models import User

from .models import Appointment
from .services import get_schedule_slots, get_taken_times, is_in_past


class SpecializationShortSerializer(ModelSerializer):
    """Nested specialization of a doctor."""

    class Meta:
        model = Specialization
        fields = ("id", "name")
        read_only_fields = fields


class DoctorShortSerializer(ModelSerializer):
    """Nested doctor: name, price and the specialization object."""

    full_name = SerializerMethodField()
    specialization = SpecializationShortSerializer(read_only=True)

    class Meta:
        model = DoctorProfile
        fields = (
            "id",
            "full_name",
            "experience_years",
            "consultation_price",
            "specialization",
        )
        read_only_fields = fields

    def get_full_name(self, obj: DoctorProfile) -> str:
        """Return the doctor's full name."""
        return str(obj)


class PatientShortSerializer(ModelSerializer):
    """Nested patient: id and full name."""

    full_name = SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "full_name")
        read_only_fields = fields

    def get_full_name(self, obj: User) -> str:
        """Return the patient's full name."""
        return f"{obj.first_name} {obj.last_name}".strip()


class AppointmentSerializer(ModelSerializer):
    """Read serializer: an appointment with nested and calculated fields.

    The queryset must come from annotate_appointments(), it provides
    the related objects and the annotated fields without extra queries.
    """

    patient_detail = PatientShortSerializer(source="patient", read_only=True)
    doctor_detail = DoctorShortSerializer(source="doctor", read_only=True)
    doctor_active_count = IntegerField(read_only=True)
    is_upcoming = BooleanField(read_only=True)

    class Meta:
        model = Appointment
        fields = (
            "id",
            "patient",
            "patient_detail",
            "doctor",
            "doctor_detail",
            "date",
            "time",
            "reason",
            "status",
            "is_upcoming",
            "doctor_active_count",
            "created_at",
        )
        read_only_fields = fields


class AppointmentCreateSerializer(ModelSerializer):
    """Write serializer: a patient books an appointment.

    The patient is taken from request.user, never from the input.
    The status is always PENDING on creation.
    """

    class Meta:
        model = Appointment
        fields = ("id", "doctor", "date", "time", "reason", "status")
        read_only_fields = ("id", "status")
        # The slot rule is checked in validate() with a translated message,
        # so the automatic UniqueConstraint validator is switched off.
        validators: list = []

    def validate_date(self, value: date_type) -> date_type:
        """Reject an appointment date in the past."""
        if value < date_type.today():
            raise ValidationError(
                _("The appointment date cannot be in the past.")
            )
        return value

    def validate(self, attrs: dict) -> dict:
        """Check the slot with the same rules as the available slots."""
        doctor = attrs.get("doctor", getattr(self.instance, "doctor", None))
        day = attrs.get("date", getattr(self.instance, "date", None))
        slot = attrs.get("time", getattr(self.instance, "time", None))
        exclude_pk = self.instance.pk if self.instance else None

        # 1. The slot must be inside the doctor's working hours
        if slot not in get_schedule_slots(doctor, day):
            raise ValidationError(
                _("The doctor does not work at the selected date and time.")
            )

        # 2. A new or moved appointment cannot start in the past
        moved = "date" in attrs or "time" in attrs
        if (self.instance is None or moved) and is_in_past(day, slot):
            raise ValidationError(
                _("The appointment time cannot be in the past.")
            )

        # 3. The slot must not be taken by an active appointment
        if slot in get_taken_times(doctor, day, exclude_pk):
            raise ValidationError(_("This time slot is already booked."))

        return attrs

    def create(self, validated_data: dict) -> Appointment:
        """Create an appointment for the current user."""
        request = self.context["request"]
        try:
            with transaction.atomic():
                return Appointment.objects.create(
                    patient=request.user, **validated_data
                )
        except IntegrityError:
            # two requests took the same slot at the same time
            raise ValidationError(_("This time slot is already booked."))

    def update(
        self, instance: Appointment, validated_data: dict
    ) -> Appointment:
        """Update an appointment, a lost slot race gives a 400 error."""
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError:
            raise ValidationError(_("This time slot is already booked."))


class AvailableSlotsQuerySerializer(Serializer):
    """Validates query params of the available-slots endpoint."""

    doctor = PrimaryKeyRelatedField(queryset=DoctorProfile.objects.all())
    date = DateField()
