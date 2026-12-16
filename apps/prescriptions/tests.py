from datetime import date, timedelta

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from apps.appointments.models import Appointment
from apps.doctor.models import DoctorProfile, Specialization
from apps.users.models import Role, User

from .models import Medication, MedicationCategory, Prescription
from .tasks import get_active_medications, send_daily_medication_reminders

LOCMEM_CACHE = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
PASSWORD = "pass12345"


@override_settings(CACHES=LOCMEM_CACHE)
class PrescriptionTestsBase(TestCase):
    def setUp(self) -> None:
        self.patient = User.objects.create_user(
            email="patient@test.kz",
            password=PASSWORD,
            first_name="Aru",
            last_name="Patient",
            role=Role.PATIENT,
        )
        self.doctor_user = User.objects.create_user(
            email="doctor@test.kz",
            password=PASSWORD,
            first_name="Dana",
            last_name="Doctor",
            role=Role.DOCTOR,
        )
        self.other_doctor_user = User.objects.create_user(
            email="other@test.kz",
            password=PASSWORD,
            first_name="Other",
            last_name="Doctor",
            role=Role.DOCTOR,
        )
        specialization = Specialization.objects.create(name="Therapy")
        self.doctor = DoctorProfile.objects.create(
            user=self.doctor_user,
            specialization=specialization,
            license_number="LIC-1",
            experience_years=5,
            consultation_price=10000,
        )
        self.appointment = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            date=date.today(),
            time="10:00",
            reason="Headache",
            status=Appointment.Status.COMPLETED,
        )
        self.category = MedicationCategory.objects.create(name="Painkillers")
        self.prescription = Prescription.objects.create(
            appointment=self.appointment,
            diagnosis="Migraine",
        )
        Medication.objects.create(
            prescription=self.prescription,
            category=self.category,
            name="Ibuprofen",
            dosage="200 mg",
            frequency="Twice a day",
            duration_days=5,
        )
        self.client = APIClient()


class PrescriptionApiTests(PrescriptionTestsBase):
    def test_retrieve_returns_medications_and_count(self) -> None:
        self.client.force_authenticate(self.patient)
        url = reverse("prescription-detail", args=[self.prescription.pk])

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["medications_count"], 1)
        medication = response.data["medications"][0]
        self.assertEqual(medication["category"]["name"], "Painkillers")

    def test_list_is_paginated(self) -> None:
        self.client.force_authenticate(self.patient)

        response = self.client.get(reverse("prescription-list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_other_doctor_does_not_see_prescription(self) -> None:
        self.client.force_authenticate(self.other_doctor_user)

        response = self.client.get(reverse("prescription-list"))

        self.assertEqual(response.data["count"], 0)

    def test_patient_cannot_create_prescription(self) -> None:
        self.client.force_authenticate(self.patient)

        response = self.client.post(
            reverse("prescription-list"),
            {"appointment": self.appointment.pk, "diagnosis": "Flu"},
        )

        self.assertEqual(response.status_code, 403)


class ActiveMedicationsTests(PrescriptionTestsBase):
    def test_course_is_active_during_duration(self) -> None:
        today = date.today()

        self.assertEqual(get_active_medications(today).count(), 1)

    def test_course_is_not_active_after_duration(self) -> None:
        later = date.today() + timedelta(days=5)

        self.assertEqual(get_active_medications(later).count(), 0)

    def test_daily_reminder_is_sent_once_a_day(self) -> None:
        self.assertEqual(send_daily_medication_reminders(), 1)
        self.assertEqual(send_daily_medication_reminders(), 0)
        self.assertEqual(len(mail.outbox), 1)


class SeedPrescriptionsTests(PrescriptionTestsBase):
    def test_seed_twice_does_not_duplicate(self) -> None:
        Prescription.objects.all().delete()

        call_command("seed_prescriptions", stdout=None)
        call_command("seed_prescriptions", stdout=None)

        self.assertEqual(Prescription.objects.count(), 1)
        self.assertTrue(Medication.objects.exists())

    def test_seed_without_completed_appointments_fails(self) -> None:
        Appointment.objects.update(status=Appointment.Status.PENDING)

        with self.assertRaises(CommandError):
            call_command("seed_prescriptions")


class QueryCountTests(PrescriptionTestsBase):
    def count_list_queries(self, url_name: str) -> int:
        self.client.force_authenticate(self.patient)
        with CaptureQueriesContext(connection) as context:
            self.client.get(reverse(url_name))
        return len(context.captured_queries)

    def add_prescriptions(self, count: int) -> None:
        for index in range(count):
            appointment = Appointment.objects.create(
                patient=self.patient,
                doctor=self.doctor,
                date=date.today(),
                time=f"{11 + index}:00",
                reason="Check-up",
                status=Appointment.Status.COMPLETED,
            )
            prescription = Prescription.objects.create(
                appointment=appointment,
                diagnosis="Flu",
            )
            Medication.objects.create(
                prescription=prescription,
                category=self.category,
                name="Paracetamol",
                dosage="500 mg",
                frequency="Once a day",
                duration_days=3,
            )

    def test_list_queries_do_not_grow(self) -> None:
        url_names = ("prescription-list", "medication-list")
        before = [self.count_list_queries(name) for name in url_names]

        self.add_prescriptions(3)

        after = [self.count_list_queries(name) for name in url_names]
        self.assertEqual(before, after)
