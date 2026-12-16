"""Fill the doctor app with demo data."""

import random
from datetime import time
from decimal import Decimal
from typing import Any

from django.core.management.base import (
    BaseCommand,
    CommandError,
    CommandParser,
)
from django.db import transaction

from apps.doctor.models import (
    DayOfWeek,
    DoctorProfile,
    DoctorSchedule,
    Specialization,
)
from apps.users.models import Role, User

SPECIALIZATIONS: tuple[tuple[str, str], ...] = (
    ("Cardiology", "Heart and blood vessels."),
    ("Neurology", "Brain and nerves."),
    ("Pediatrics", "Health of children."),
    ("Dermatology", "Skin, hair and nails."),
    ("Therapy", "General health and first visit."),
    ("Orthopedics", "Bones, joints and muscles."),
)
WORKING_DAYS = (
    DayOfWeek.MONDAY,
    DayOfWeek.TUESDAY,
    DayOfWeek.WEDNESDAY,
    DayOfWeek.THURSDAY,
    DayOfWeek.FRIDAY,
)
MORNING = (time(9, 0), time(13, 0))
AFTERNOON = (time(14, 0), time(18, 0))
LICENSE_PREFIX = "DOC-SEED-"
MIN_EXPERIENCE = 1
MAX_EXPERIENCE = 30
PRICES = (Decimal("5000"), Decimal("7000"), Decimal("9000"), Decimal("12000"))
BIO = "Demo doctor created by seed_doctors."


class Command(BaseCommand):
    """Create specializations, doctor profiles and working hours."""

    help = (
        "Create specializations, a profile for every doctor user without "
        "one, and working hours Monday-Friday for every profile without "
        "hours. Run seed_users first."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the --clear flag."""
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete the profiles and hours made by this command first.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Create the records; running twice creates no duplicates."""
        if options["clear"]:
            self.clear()

        specializations = self.create_specializations()
        profiles = self.create_profiles(specializations)
        schedules = self.create_schedules()

        self.stdout.write(
            self.style.SUCCESS(
                f"Specializations: {len(specializations)} in total\n"
                f"Doctor profiles: {profiles} created\n"
                f"Working hours:   {schedules} created"
            )
        )

    def clear(self) -> None:
        """Delete the profiles made by this command and their hours."""
        deleted, _ = DoctorProfile.objects.filter(
            license_number__startswith=LICENSE_PREFIX
        ).delete()
        self.stdout.write(f"Deleted {deleted} doctor records.")

    def create_specializations(self) -> list[Specialization]:
        """Create the specializations which do not exist yet."""
        existing = set(Specialization.objects.values_list("name", flat=True))
        Specialization.objects.bulk_create(
            [
                Specialization(name=name, description=description)
                for name, description in SPECIALIZATIONS
                if name not in existing
            ]
        )
        return list(Specialization.objects.all())

    def create_profiles(self, specializations: list[Specialization]) -> int:
        """Give a profile to every active doctor user without one."""
        users = list(
            User.objects.filter(
                role=Role.DOCTOR,
                is_active=True,
                doctor_profile__isnull=True,
            ).order_by("pk")
        )
        if not users and not DoctorProfile.objects.exists():
            raise CommandError("No doctor users. Run seed_users first.")

        profiles = [
            DoctorProfile(
                user=user,
                specialization=specializations[index % len(specializations)],
                license_number=f"{LICENSE_PREFIX}{user.pk:05d}",
                experience_years=random.randint(
                    MIN_EXPERIENCE, MAX_EXPERIENCE
                ),
                bio=BIO,
                consultation_price=random.choice(PRICES),
            )
            for index, user in enumerate(users)
        ]
        DoctorProfile.objects.bulk_create(profiles)
        return len(profiles)

    def create_schedules(self) -> int:
        """Add hours Monday-Friday to every profile without hours."""
        doctors = DoctorProfile.objects.filter(schedules__isnull=True)
        schedules = []
        for doctor in doctors:
            for day in WORKING_DAYS:
                start, end = random.choice((MORNING, AFTERNOON))
                schedules.append(
                    DoctorSchedule(
                        doctor=doctor,
                        day_of_week=day,
                        start_time=start,
                        end_time=end,
                    )
                )
        DoctorSchedule.objects.bulk_create(schedules)
        return len(schedules)
