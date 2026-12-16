
"""Serializers for the reviews API."""

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.appointments.models import Appointment
from apps.doctor.models import DoctorProfile
from apps.users.models import User

from .models import Review


class ReviewDoctorSerializer(serializers.ModelSerializer):
    """Short doctor data inside a review."""

    full_name = serializers.CharField(source="__str__", read_only=True)
    specialization = serializers.CharField(
        source="specialization.name", read_only=True
    )

    class Meta:
        """Doctor serializer configuration."""

        model = DoctorProfile
        fields = ["id", "full_name", "specialization"]


class ReviewReadSerializer(serializers.ModelSerializer):
    """Serializer for reading review details.

    The doctor is a nested object; of the patient only the first name is
    shown, because reviews are public.
    """

    appointment = serializers.IntegerField(
        source="appointment_id",
        read_only=True,
    )
    visit_date = serializers.DateField(
        source="appointment.date",
        read_only=True,
    )
    doctor = ReviewDoctorSerializer(
        source="appointment.doctor",
        read_only=True,
    )
    patient_name = serializers.CharField(
        source="appointment.patient.first_name",
        read_only=True,
    )

    class Meta:
        """Read serializer configuration."""

        model = Review
        fields = [
            "id",
            "appointment",
            "visit_date",
            "doctor",
            "patient_name",
            "rating",
            "comment",
            "created_at",
        ]


class ReviewWriteSerializer(serializers.ModelSerializer):
    """Serializer for creating and updating reviews."""

    class Meta:
        """Write serializer configuration."""

        model = Review
        fields = [
            "appointment",
            "rating",
            "comment",
        ]

    def validate_appointment(self, appointment: Appointment) -> Appointment:
        """Validate appointment ownership and review eligibility."""
        user: User = self.context["request"].user

        if self.instance is not None:
            if appointment != self.instance.appointment:
                raise serializers.ValidationError(
                    _("Appointment cannot be changed.")
                )
            return appointment

        if user.role != User.Role.PATIENT:
            raise serializers.ValidationError(
                _("Only patients can create reviews.")
            )

        if appointment.patient_id != user.pk:
            raise serializers.ValidationError(
                _("You can review only your own appointment.")
            )

        if appointment.status != Appointment.Status.COMPLETED:
            raise serializers.ValidationError(
                _("You can review only a completed appointment.")
            )

        if Review.objects.filter(appointment=appointment).exists():
            raise serializers.ValidationError(
                _("This appointment already has a review.")
            )

        return appointment
