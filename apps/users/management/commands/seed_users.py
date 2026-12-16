"""Management command that fills the users table with demo accounts."""

from argparse import ArgumentParser
from typing import Any

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.users.models import Role, User

SEED_DOMAIN = "@users.seed.medconnect.test"
SEED_PASSWORD = "seedpass12345"
LANGUAGES = ("en", "ru", "kk")
FIRST_NAMES = (
    "Aigerim",
    "Dana",
    "Aruzhan",
    "Madina",
    "Nurlan",
    "Arman",
    "Daniyar",
    "Timur",
)
LAST_NAMES = (
    "Akhmetova",
    "Serikov",
    "Nurlanov",
    "Bekova",
    "Omarov",
    "Sadykova",
)


class Command(BaseCommand):
    """Create demo patients, doctors and admins.

    The command is idempotent: the demo users are found by e-mail,
    so a second run creates only the missing accounts.
    Use --clear to delete the demo users and start from zero.
    """

    help = "Fill the database with demo patients, doctors and admins."

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Declare the command line options."""
        parser.add_argument(
            "--patients", type=int, default=20, help="number of patients"
        )
        parser.add_argument(
            "--doctors", type=int, default=5, help="number of doctors"
        )
        parser.add_argument(
            "--admins", type=int, default=2, help="number of admins"
        )
        parser.add_argument(
            "--inactive",
            type=int,
            default=3,
            help="how many demo patients are deactivated",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="delete the demo users before creating them",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Run the command."""
        if options["clear"]:
            self._clear()

        # The password is hashed only once: bulk_create does not call
        # set_password, so the hash is put into every new user.
        password_hash: str = make_password(SEED_PASSWORD)

        users: list[User] = []
        users += self._build_users(Role.PATIENT, options["patients"])
        users += self._build_users(Role.DOCTOR, options["doctors"])
        users += self._build_users(Role.ADMIN, options["admins"])

        for user in users:
            user.password = password_hash

        created: list[User] = User.objects.bulk_create(users)
        deactivated: int = self._deactivate_patients(options["inactive"])

        total: int = User.all_objects.filter(
            email__endswith=SEED_DOMAIN
        ).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"New users: {len(created)}, inactive: {deactivated}, "
                f"total demo: {total}. Password: {SEED_PASSWORD}"
            )
        )

    def _clear(self) -> None:
        """Delete the demo users (real delete, not soft delete)."""
        deleted, _ = User.all_objects.filter(
            email__endswith=SEED_DOMAIN
        ).delete()
        self.stdout.write(f"Deleted rows: {deleted}.")

    def _build_users(self, role: str, count: int) -> list[User]:
        """Build the missing demo users of the role in memory."""
        emails: list[str] = [
            f"{role}{number}{SEED_DOMAIN}" for number in range(1, count + 1)
        ]
        existing: set[str] = set(
            User.all_objects.filter(email__in=emails).values_list(
                "email", flat=True
            )
        )

        users: list[User] = []
        for number, email in enumerate(emails, start=1):
            if email in existing:
                continue
            users.append(
                User(
                    email=email,
                    first_name=FIRST_NAMES[number % len(FIRST_NAMES)],
                    last_name=LAST_NAMES[number % len(LAST_NAMES)],
                    role=role,
                    phone=f"+7701{number:07d}",
                    preferred_language=LANGUAGES[number % len(LANGUAGES)],
                    is_staff=role == Role.ADMIN,
                )
            )
        return users

    def _deactivate_patients(self, count: int) -> int:
        """Turn off the last demo patients, so the filters have data."""
        ids: list[int] = list(
            User.objects.filter(email__endswith=SEED_DOMAIN, role=Role.PATIENT)
            .order_by("-id")
            .values_list("id", flat=True)[:count]
        )
        return User.objects.filter(id__in=ids).update(is_active=False)
