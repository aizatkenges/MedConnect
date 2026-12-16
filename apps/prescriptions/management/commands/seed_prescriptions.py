"""Fill the prescriptions app with test data."""

import random
from typing import Any

from django.core.management.base import (
    BaseCommand,
    CommandError,
    CommandParser,
)
from django.db import transaction

from apps.appointments.models import Appointment
from apps.prescriptions.models import (
    Medication,
    MedicationCategory,
    Prescription,
)

CATEGORIES: tuple[tuple[str, str], ...] = (
    ("Antibiotics", "Medicines against bacterial infections."),
    ("Painkillers", "Medicines that reduce pain."),
    ("Antivirals", "Medicines against viral infections."),
    ("Vitamins", "Vitamins and minerals."),
    ("Antihistamines", "Medicines against allergy."),
    ("Antipyretics", "Medicines that reduce fever."),
)

DIAGNOSES: tuple[str, ...] = (
    "Acute respiratory infection",
    "Seasonal allergy",
    "Migraine",
    "Vitamin D deficiency",
    "Bronchitis",
    "Gastritis",
    "Influenza",
)

# name, dosage, frequency, category name
MEDICATIONS: tuple[tuple[str, str, str, str], ...] = (
    ("Amoxicillin", "500 mg", "3 times a day", "Antibiotics"),
    ("Azithromycin", "250 mg", "Once a day", "Antibiotics"),
    ("Ibuprofen", "200 mg", "Twice a day", "Painkillers"),
    ("Paracetamol", "500 mg", "When the fever is high", "Antipyretics"),
    ("Oseltamivir", "75 mg", "Twice a day", "Antivirals"),
    ("Vitamin D3", "2000 IU", "Once a day", "Vitamins"),
    ("Loratadine", "10 mg", "Once a day", "Antihistamines"),
)

INSTRUCTIONS: tuple[str, ...] = (
    "Take after meals.",
    "Drink a full glass of water.",
    "Do not take with alcohol.",
    "",
)

NOTES = "Created by the seed_prescriptions command."
MIN_MEDICATIONS = 1
MAX_MEDICATIONS = 3
MIN_DURATION_DAYS = 3
MAX_DURATION_DAYS = 14


class Command(BaseCommand):
    """Create categories, prescriptions and medications."""

    help = (
        "Create medication categories, one prescription for every "
        "completed appointment and 1-3 medications for each prescription."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the --clear flag."""
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete prescriptions, medications and categories first.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Create the records, running twice does not create duplicates."""
        if options["clear"]:
            self.clear()

        categories = self.create_categories()
        prescriptions = self.create_prescriptions()
        medications = self.create_medications(prescriptions, categories)

        self.stdout.write(
            self.style.SUCCESS(
                f"Categories:    {categories['created']} created\n"
                f"Prescriptions: {len(prescriptions)} created\n"
                f"Medications:   {medications} created"
            )
        )

    def clear(self) -> None:
        """Delete all records of the prescriptions app."""
        Medication.objects.all().delete()
        Prescription.objects.all().delete()
        MedicationCategory.objects.all().delete()
        self.stdout.write("Prescriptions data was deleted.")

    def create_categories(self) -> dict[str, Any]:
        """Create the categories which do not exist yet."""
        existing = set(
            MedicationCategory.objects.values_list("name", flat=True)
        )
        new_categories = [
            MedicationCategory(name=name, description=description)
            for name, description in CATEGORIES
            if name not in existing
        ]
        MedicationCategory.objects.bulk_create(new_categories)

        by_name = {
            category.name: category
            for category in MedicationCategory.objects.all()
        }
        return {"created": len(new_categories), "by_name": by_name}

    def create_prescriptions(self) -> list[Prescription]:
        """Create a prescription for each completed appointment without one."""
        completed = Appointment.objects.filter(
            status=Appointment.Status.COMPLETED,
        )
        if not completed.exists():
            raise CommandError(
                "No completed appointments. Run seed_appointments first."
            )

        appointments = completed.filter(prescription__isnull=True)
        prescriptions = [
            Prescription(
                appointment=appointment,
                diagnosis=random.choice(DIAGNOSES),
                notes=NOTES,
            )
            for appointment in appointments
        ]
        return Prescription.objects.bulk_create(prescriptions)

    def create_medications(
        self,
        prescriptions: list[Prescription],
        categories: dict[str, Any],
    ) -> int:
        """Create 1-3 medications for each new prescription."""
        by_name: dict[str, MedicationCategory] = categories["by_name"]
        medications: list[Medication] = []

        for prescription in prescriptions:
            count = random.randint(MIN_MEDICATIONS, MAX_MEDICATIONS)
            for name, dosage, frequency, category_name in random.sample(
                MEDICATIONS, count
            ):
                medications.append(
                    Medication(
                        prescription=prescription,
                        category=by_name.get(category_name),
                        name=name,
                        dosage=dosage,
                        frequency=frequency,
                        duration_days=random.randint(
                            MIN_DURATION_DAYS, MAX_DURATION_DAYS
                        ),
                        instructions=random.choice(INSTRUCTIONS),
                    )
                )

        Medication.objects.bulk_create(medications)
        return len(medications)
