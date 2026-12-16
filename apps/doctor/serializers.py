"""Serializers of the doctor app: one for reading, one for writing."""

from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from rest_framework.serializers import (
    CharField,
    FloatField,
    IntegerField,
    ModelSerializer,
    PrimaryKeyRelatedField,
    StringRelatedField,
    ValidationError,
)

from apps.users.models import Role, User

from .models import DoctorProfile, DoctorSchedule, Specialization


class SpecializationReadSerializer(ModelSerializer):
    """Specialization in responses."""

    class Meta:
        model = Specialization
        fields = ("id", "name", "description")
        read_only_fields = fields


class SpecializationWriteSerializer(ModelSerializer):
    """Create or change a specialization (admins only)."""

    class Meta:
        model = Specialization
        fields = ("name", "description")

    def validate_name(self, value: str) -> str:
        """Names are unique without looking at the letter case."""
        value = value.strip()
        same = Specialization.objects.filter(name__iexact=value)
        if self.instance is not None:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise ValidationError(
                _("A specialization with this name already exists.")
            )
        return value


class DoctorUserSerializer(ModelSerializer):
    """Short user data inside a doctor profile."""

    class Meta:
        model = User
        fields = ("id", "first_name", "last_name", "email")
        read_only_fields = fields


class DoctorProfileReadSerializer(ModelSerializer):
    """Doctor with nested user and specialization and calculated fields.

    average_rating and completed_visits come from annotate() in the view.
    """

    user = DoctorUserSerializer(read_only=True)
    specialization = SpecializationReadSerializer(read_only=True)
    average_rating = FloatField(read_only=True, default=None)
    completed_visits = IntegerField(read_only=True, default=0)

    class Meta:
        model = DoctorProfile
        fields = (
            "id",
            "user",
            "specialization",
            "license_number",
            "experience_years",
            "bio",
            "consultation_price",
            "average_rating",
            "completed_visits",
        )
        read_only_fields = fields


class DoctorProfileWriteSerializer(ModelSerializer):
    """Create a doctor profile (admin) or change it (admin or the doctor)."""

    user = PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.DOCTOR, is_active=True),
        error_messages={
            "does_not_exist": gettext_lazy(
                "Selected user is not an active doctor."
            ),
        },
    )

    class Meta:
        model = DoctorProfile
        fields = (
            "user",
            "specialization",
            "license_number",
            "experience_years",
            "bio",
            "consultation_price",
        )

    def validate_user(self, user: User) -> User:
        """One profile per user, and the user cannot be changed later."""
        if self.instance is not None:
            if user.pk != self.instance.user_id:
                raise ValidationError(
                    _("The user of a doctor profile cannot be changed.")
                )
            return user
        if DoctorProfile.objects.filter(user=user).exists():
            raise ValidationError(_("This doctor already has a profile."))
        return user

    def validate_license_number(self, value: str) -> str:
        """License numbers are stored without spaces, in upper case."""
        return value.strip().upper()


class DoctorScheduleReadSerializer(ModelSerializer):
    """Working hours in responses, with the translated day name."""

    doctor_name = StringRelatedField(source="doctor")
    day_label = CharField(source="get_day_of_week_display", read_only=True)

    class Meta:
        model = DoctorSchedule
        fields = (
            "id",
            "doctor",
            "doctor_name",
            "day_of_week",
            "day_label",
            "start_time",
            "end_time",
        )
        read_only_fields = fields


class DoctorScheduleWriteSerializer(ModelSerializer):
    """Create or change working hours.

    Checks: start < end, no overlap with other hours of the same doctor
    on the same day, and a doctor can manage only their own schedule.
    """

    class Meta:
        model = DoctorSchedule
        fields = ("doctor", "day_of_week", "start_time", "end_time")

    def validate_doctor(self, doctor: DoctorProfile) -> DoctorProfile:
        """Stop a doctor from adding hours to another doctor."""
        user = self.context["request"].user
        if user.role == Role.DOCTOR and doctor.user_id != user.id:
            raise ValidationError(
                _("You can manage only your own schedule.")
            )
        return doctor

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the time order and the overlap with other hours."""
        instance = self.instance
        start = attrs.get("start_time", getattr(instance, "start_time", None))
        end = attrs.get("end_time", getattr(instance, "end_time", None))
        if start and end and start >= end:
            raise ValidationError(
                {"end_time": _("End time must be later than start time.")}
            )

        schedule = DoctorSchedule(
            pk=getattr(instance, "pk", None),
            doctor=attrs.get("doctor", getattr(instance, "doctor", None)),
            day_of_week=attrs.get(
                "day_of_week", getattr(instance, "day_of_week", None)
            ),
            start_time=start,
            end_time=end,
        )
        if schedule.overlapping().exists():
            raise ValidationError(
                _("These working hours overlap another schedule.")
            )
        return attrs
