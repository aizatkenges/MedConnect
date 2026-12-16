"""Management command that fills the database with demo appointments."""

import random
from argparse import ArgumentParser
from datetime import date, time, timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.appointments.services import get_schedule_slots, get_taken_times
from apps.doctor.models import (
    DayOfWeek,
    DoctorProfile,
    DoctorSchedule,
    Specialization,
)
from apps.users.models import Role, User

SEED_DOMAIN = "@seed.medconnect.test"
SEED_PASSWORD = "seedpass12345"
LANGUAGES = ("en", "ru", "kk")
SPECIALIZATIONS = (
    "Cardiology",
    "Neurology",
    "Pediatrics",
    "Dermatology",
    "Therapy",
    "Orthopedics",
)
WORKING_DAYS = (
    DayOfWeek.MONDAY,
    DayOfWeek.TUESDAY,
    DayOfWeek.WEDNESDAY,
    DayOfWeek.THURSDAY,
    DayOfWeek.FRIDAY,
    DayOfWeek.SATURDAY,
)
REASONS = (
    "Regular checkup",
    "Headache for several days",
    "Back pain",
    "Skin rash",
    "Follow-up visit",
    "Blood pressure control",
    "Vaccination",
    "Consultation about test results",
)
# (status, weight) pairs: a visit in the past is finished or cancelled,
# a future one is waiting, confirmed or cancelled.
PAST_STATUSES = (
    (Appointment.Status.COMPLETED, 75),
    (Appointment.Status.CANCELLED, 25),
)
FUTURE_STATUSES = (
    (Appointment.Status.PENDING, 40),
    (Appointment.Status.CONFIRMED, 45),
    (Appointment.Status.CANCELLED, 15),
)
DAYS_BACK = 21
DAYS_AHEAD = 21
ATTEMPTS_PER_APPOINTMENT = 30


class Command(BaseCommand):
    """Create doctors, patients, schedules and appointments.

    The command is idempotent: the demo users are found by e-mail and the
    appointments are added only until the requested number is reached,
    so a second run creates nothing new. Use --clear to start from zero.
    """

    help = "Fill the database with demo doctors, patients and appointments."

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Declare the command line options."""
        parser.add_argument(
            "--doctors", type=int, default=5, help="number of doctors"
        )
        parser.add_argument(
            "--patients", type=int, default=10, help="number of patients"
        )
        parser.add_argument(
            "--count",
            type=int,
            default=60,
            help="number of demo appointments",
        )
        parser.add_argument(
            "--seed", type=int, default=42, help="random seed"
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="delete the demo data before creating it",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Run the command."""
        rng = random.Random(options["seed"])

        if options["clear"]:
            self._clear()

        doctors = self._create_doctors(options["doctors"])
        patients = self._create_patients(options["patients"])
        created = self._create_appointments(
            doctors, patients, options["count"], rng
        )

        total = self._seed_appointments().count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Doctors: {len(doctors)}, patients: {len(patients)}, "
                f"new appointments: {created}, total demo: {total}."
            )
        )

    def _seed_appointments(self) -> Any:
        """Return the appointments of the demo patients."""
        return Appointment.objects.filter(
            patient__email__endswith=SEED_DOMAIN
        )

    def _clear(self) -> None:
        """Delete the demo users, their profiles and appointments."""
        deleted, _ = User.all_objects.filter(
            email__endswith=SEED_DOMAIN
        ).delete()
        self.stdout.write(f"Deleted rows: {deleted}.")

    def _create_user(self, email: str, role: str, number: int) -> User:
        """Return the demo user with this e-mail, create it if missing."""
        user = User.all_objects.filter(email=email).first()
        if user is None:
            user = User.objects.create_user(
                email=email,
                password=SEED_PASSWORD,
                first_name=f"{role.capitalize()}{number}",
                last_name="Demo",
                role=role,
                preferred_language=LANGUAGES[number % len(LANGUAGES)],
            )
        return user

    def _create_doctors(self, count: int) -> list[DoctorProfile]:
        """Create demo doctors with a specialization and a schedule."""
        specializations = [
            Specialization.objects.get_or_create(name=name)[0]
            for name in SPECIALIZATIONS
        ]
        doctors: list[DoctorProfile] = []
        for number in range(1, count + 1):
            user = self._create_user(
                f"doctor{number}{SEED_DOMAIN}", Role.DOCTOR, number
            )
            doctor, _ = DoctorProfile.objects.get_or_create(
                user=user,
                defaults={
                    "specialization": specializations[
                        number % len(specializations)
                    ],
                    "license_number": f"SEED-{number:04d}",
                    "experience_years": 3 + number % 20,
                    "bio": "Demo doctor created by seed_appointments.",
                    "consultation_price": 5000 + 500 * (number % 10),
                },
            )
            for day in WORKING_DAYS:
                DoctorSchedule.objects.get_or_create(
                    doctor=doctor,
                    day_of_week=day,
                    defaults={
                        "start_time": time(9, 0),
                        "end_time": time(17, 0),
                    },
                )
            doctors.append(doctor)
        return doctors

    def _create_patients(self, count: int) -> list[User]:
        """Create demo patients."""
        return [
            self._create_user(
                f"patient{number}{SEED_DOMAIN}", Role.PATIENT, number
            )
            for number in range(1, count + 1)
        ]

    def _create_appointments(
        self,
        doctors: list[DoctorProfile],
        patients: list[User],
        count: int,
        rng: random.Random,
    ) -> int:
        """Add appointments until the demo total reaches count."""
        if not doctors or not patients:
            return 0

        missing = count - self._seed_appointments().count()
        today = timezone.localdate()
        created = 0

        for _ in range(max(missing, 0)):
            slot = self._pick_free_slot(doctors, today, rng)
            if slot is None:
                break
            doctor, day, start = slot
            Appointment.objects.create(
                patient=rng.choice(patients),
                doctor=doctor,
                date=day,
                time=start,
                reason=rng.choice(REASONS),
                status=self._pick_status(day, today, rng),
            )
            created += 1
        return created

    def _pick_free_slot(
        self,
        doctors: list[DoctorProfile],
        today: date,
        rng: random.Random,
    ) -> tuple[DoctorProfile, date, time] | None:
        """Return a random free slot of a random doctor, or None."""
        for _ in range(ATTEMPTS_PER_APPOINTMENT):
            doctor = rng.choice(doctors)
            day = today + timedelta(
                days=rng.randint(-DAYS_BACK, DAYS_AHEAD)
            )
            free = [
                slot
                for slot in get_schedule_slots(doctor, day)
                if slot not in get_taken_times(doctor, day)
            ]
            if free:
                return doctor, day, rng.choice(free)
        return None

    @staticmethod
    def _pick_status(day: date, today: date, rng: random.Random) -> str:
        """Choose a realistic status for the date."""
        choices = PAST_STATUSES if day < today else FUTURE_STATUSES
        statuses, weights = zip(*choices, strict=True)
        return rng.choices(statuses, weights=weights)[0]
