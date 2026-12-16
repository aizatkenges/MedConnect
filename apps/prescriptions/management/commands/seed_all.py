"""Run the seed commands of all apps in the right order."""

from typing import Any

from django.core.management import call_command, get_commands
from django.core.management.base import BaseCommand

# The order matters: every app uses the data of the apps before it.
SEED_COMMANDS: tuple[str, ...] = (
    "seed_users",
    "seed_doctors",
    "seed_appointments",
    "seed_prescriptions",
    "seed_reviews",
)


class Command(BaseCommand):
    """Fill the whole database with one command."""

    help = (
        "Run seed_users, seed_doctors, seed_appointments, "
        "seed_prescriptions and seed_reviews one after another."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        """Call every seed command which exists in the project."""
        available = get_commands()

        for command in SEED_COMMANDS:
            if command not in available:
                self.stdout.write(
                    self.style.WARNING(f"{command}: not found, skipped.")
                )
                continue

            self.stdout.write(f"Running {command}...")
            call_command(command)

        self.stdout.write(self.style.SUCCESS("Database is filled."))
