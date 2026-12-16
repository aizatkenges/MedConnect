from datetime import date as date_type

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

from apps.doctor.models import DoctorProfile, DoctorSchedule, Specialization
from apps.users.models import User

from .models import Appointment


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
        return str(obj)


class PatientShortSerializer(ModelSerializer):
    """Nested patient: id and full name."""

    full_name = SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "full_name")
        read_only_fields = fields

    def get_full_name(self, obj: User) -> str:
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
        """The appointment date cannot be in the past."""
        if value < date_type.today():
            raise ValidationError(_("The appointment date cannot be in the past."))
        return value

    def validate(self, attrs: dict) -> dict:
        doctor = attrs.get("doctor", getattr(self.instance, "doctor", None))
        day = attrs.get("date", getattr(self.instance, "date", None))
        time = attrs.get("time", getattr(self.instance, "time", None))

        # 1. The doctor must work on this weekday and at this time
        weekday = day.strftime("%A").lower()
        schedules = [
            s for s in DoctorSchedule.objects.filter(doctor=doctor)
            if s.day_of_week.strip().lower() == weekday
        ]
        if not any(s.start_time <= time < s.end_time for s in schedules):
            raise ValidationError(
                _("The doctor does not work at the selected date and time.")
            )

        # 2. The slot must not be taken by an active appointment
        taken = Appointment.objects.filter(
            doctor=doctor, date=day, time=time
        ).exclude(status=Appointment.Status.CANCELLED)
        if self.instance is not None:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise ValidationError(_("This time slot is already booked."))

        return attrs

    def create(self, validated_data: dict) -> Appointment:
        request = self.context["request"]
        return Appointment.objects.create(
            patient=request.user, **validated_data
        )


class AvailableSlotsQuerySerializer(Serializer):
    """Validates query params of the available-slots endpoint."""

    doctor = PrimaryKeyRelatedField(queryset=DoctorProfile.objects.all())
    date = DateField()
