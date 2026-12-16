
"""Seed data for testing the reviews application."""
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.doctor.models import DoctorProfile, Specialization
from apps.reviews.models import Review
from apps.users.models import User


class Command(BaseCommand):
    """Create sample data for reviews and background tasks."""

    help = "Create sample doctor, patient, appointment and review."

    @transaction.atomic
    def handle(
        self,
        *args: Any,
        **options: Any,
    ) -> None:
        """Create seed data without duplicating existing records."""
        doctor_user, created = User.objects.get_or_create(
            email="doctor.seed@medconnect.local",
            defaults={
                "first_name": "Test",
                "last_name": "Doctor",
                "role": User.Role.DOCTOR,
                "preferred_language": "en",
            },
        )
        if created:
            doctor_user.set_password("TestPassword123!")
            doctor_user.save(update_fields=["password"])

        patient, created = User.objects.get_or_create(
            email="patient.seed@medconnect.local",
            defaults={
                "first_name": "Test",
                "last_name": "Patient",
                "role": User.Role.PATIENT,
                "preferred_language": "en",
            },
        )
        if created:
            patient.set_password("TestPassword123!")
            patient.save(update_fields=["password"])

        specialization, _ = Specialization.objects.get_or_create(
            name="General Medicine",
            defaults={"description": "Seed specialization"},
        )

        doctor, _ = DoctorProfile.objects.get_or_create(
            user=doctor_user,
            defaults={
                "specialization": specialization,
                "license_number": "SEED-DOCTOR-001",
                "experience_years": 5,
                "bio": "Seed doctor for testing.",
                "consultation_price": Decimal("5000.00"),
            },
        )

        appointment_date = timezone.localdate() - timedelta(days=1)

        appointment, _ = Appointment.objects.get_or_create(
            doctor=doctor,
            date=appointment_date,
            time="10:00",
            defaults={
                "patient": patient,
                "reason": "Seed appointment for review testing",
                "status": Appointment.Status.COMPLETED,
            },
        )

        review, review_created = Review.objects.get_or_create(
            appointment=appointment,
            defaults={
                "rating": 5,
                "comment": "Excellent service. Seed review.",
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Seed data created successfully.\n"
                f"Doctor: {doctor_user.email}\n"
                f"Patient: {patient.email}\n"
                f"Appointment ID: {appointment.pk}\n"
                f"Review ID: {review.pk}\n"
                f"New review created: {review_created}"
            )
        )
