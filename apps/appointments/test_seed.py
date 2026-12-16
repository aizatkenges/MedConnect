"""Tests of the seed_appointments management command."""

from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.doctor.models import DoctorProfile, DoctorSchedule
from apps.users.models import User

from .models import Appointment

LOCMEM_CACHE = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
OPTIONS = {"doctors": 3, "patients": 4, "count": 25}


def run_seed(**options: object) -> str:
    """Run the command and return what it printed."""
    out = StringIO()
    call_command("seed_appointments", stdout=out, **{**OPTIONS, **options})
    return out.getvalue()


@override_settings(CACHES=LOCMEM_CACHE)
class SeedAppointmentsTests(TestCase):
    """The command fills the tables and can be repeated safely."""

    def setUp(self) -> None:
        """Start every test with an empty cache."""
        cache.clear()

    def test_creates_all_related_data(self) -> None:
        """Doctors, patients, schedules and appointments are created."""
        run_seed()

        self.assertEqual(DoctorProfile.objects.count(), 3)
        self.assertEqual(User.objects.filter(role="patient").count(), 4)
        self.assertEqual(DoctorSchedule.objects.count(), 3 * 6)
        self.assertEqual(Appointment.objects.count(), 25)

    def test_uses_every_status(self) -> None:
        """Demo data contains appointments of all statuses."""
        run_seed(count=60)

        statuses = set(Appointment.objects.values_list("status", flat=True))
        self.assertEqual(statuses, set(Appointment.Status.values))

    def test_second_run_adds_nothing(self) -> None:
        """Running the command again does not create duplicates."""
        run_seed()
        run_seed()

        self.assertEqual(Appointment.objects.count(), 25)
        self.assertEqual(DoctorProfile.objects.count(), 3)
        self.assertEqual(User.objects.count(), 3 + 4)

    def test_clear_removes_demo_data(self) -> None:
        """The --clear option deletes the demo data and creates it again."""
        run_seed()
        output = run_seed(clear=True, count=10)

        self.assertIn("total demo: 10", output)
        self.assertEqual(Appointment.objects.count(), 10)

    def test_does_not_touch_real_users(self) -> None:
        """Users outside the demo domain survive --clear."""
        real = User.objects.create_user(
            email="real@clinic.kz", password="pass12345", role="patient"
        )
        run_seed()
        run_seed(clear=True)

        self.assertTrue(User.objects.filter(pk=real.pk).exists())
