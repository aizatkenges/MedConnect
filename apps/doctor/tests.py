from datetime import date, time, timedelta
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from apps.appointments.models import Appointment
from apps.users.models import Role, User

from .caches import SpecializationListCache
from .models import DayOfWeek, DoctorProfile, DoctorSchedule, Specialization
from .tasks import send_weekly_schedule_summaries

LOCMEM_CACHE = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
PASSWORD = "pass12345"


def make_user(email: str, role: str, **extra) -> User:
    return User.objects.create_user(
        email=email,
        password=PASSWORD,
        first_name="Test",
        last_name=email.split("@")[0],
        role=role,
        **extra,
    )


@override_settings(CACHES=LOCMEM_CACHE)
class DoctorTestsBase(TestCase):
    def setUp(self) -> None:
        cache.clear()
        self.client = APIClient()
        self.admin = make_user("admin@test.kz", Role.ADMIN)
        self.patient = make_user("patient@test.kz", Role.PATIENT)
        self.doctor_user = make_user("doctor@test.kz", Role.DOCTOR)
        self.other_doctor_user = make_user("other@test.kz", Role.DOCTOR)
        self.free_doctor_user = make_user("free@test.kz", Role.DOCTOR)
        self.therapy = Specialization.objects.create(name="Therapy")
        self.doctor = DoctorProfile.objects.create(
            user=self.doctor_user,
            specialization=self.therapy,
            license_number="LIC-1",
            experience_years=5,
            consultation_price=5000,
        )
        self.other_doctor = DoctorProfile.objects.create(
            user=self.other_doctor_user,
            specialization=self.therapy,
            license_number="LIC-2",
            experience_years=10,
            consultation_price=9000,
        )
        self.schedule = DoctorSchedule.objects.create(
            doctor=self.doctor,
            day_of_week=DayOfWeek.MONDAY,
            start_time=time(9, 0),
            end_time=time(13, 0),
        )


class SpecializationApiTests(DoctorTestsBase):
    def test_everyone_can_read_list(self) -> None:
        response = self.client.get(reverse("specialization-list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_list_is_cached_and_cleared_on_change(self) -> None:
        self.client.get(reverse("specialization-list"))
        with CaptureQueriesContext(connection) as context:
            self.client.get(reverse("specialization-list"))
        self.assertEqual(len(context.captured_queries), 0)

        Specialization.objects.create(name="Neurology")

        self.assertIsNone(cache.get(SpecializationListCache.CACHE_KEY))
        response = self.client.get(reverse("specialization-list"))
        self.assertEqual(response.data["count"], 2)

    def test_patient_cannot_create(self) -> None:
        self.client.force_authenticate(self.patient)

        response = self.client.post(
            reverse("specialization-list"), {"name": "Cardiology"}
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_creates_and_name_is_unique(self) -> None:
        self.client.force_authenticate(self.admin)

        created = self.client.post(
            reverse("specialization-list"), {"name": "Cardiology"}
        )
        duplicate = self.client.post(
            reverse("specialization-list"), {"name": "therapy"}
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["name"], "Cardiology")
        self.assertEqual(duplicate.status_code, 400)


class DoctorProfileApiTests(DoctorTestsBase):
    def test_list_has_nested_data_and_filters(self) -> None:
        response = self.client.get(
            reverse("doctor-list"), {"consultation_price__gte": 6000}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        doctor = response.data["results"][0]
        self.assertEqual(doctor["specialization"]["name"], "Therapy")
        self.assertEqual(doctor["user"]["email"], "other@test.kz")
        self.assertEqual(doctor["completed_visits"], 0)

    def test_list_queries_do_not_grow(self) -> None:
        with CaptureQueriesContext(connection) as before:
            self.client.get(reverse("doctor-list"))
        DoctorProfile.objects.create(
            user=self.free_doctor_user,
            specialization=self.therapy,
            license_number="LIC-3",
            experience_years=1,
            consultation_price=3000,
        )
        with CaptureQueriesContext(connection) as after:
            self.client.get(reverse("doctor-list"))

        self.assertEqual(
            len(before.captured_queries), len(after.captured_queries)
        )

    def test_me_returns_own_profile(self) -> None:
        self.client.force_authenticate(self.doctor_user)

        response = self.client.get(reverse("doctor-me"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], self.doctor.pk)

    def test_patient_has_no_profile(self) -> None:
        self.client.force_authenticate(self.patient)

        response = self.client.get(reverse("doctor-me"))

        self.assertEqual(response.status_code, 404)

    def test_schedule_action_is_monday_first(self) -> None:
        DoctorSchedule.objects.create(
            doctor=self.doctor,
            day_of_week=DayOfWeek.FRIDAY,
            start_time=time(9, 0),
            end_time=time(12, 0),
        )

        response = self.client.get(
            reverse("doctor-schedule", args=[self.doctor.pk])
        )

        days = [item["day_of_week"] for item in response.data]
        self.assertEqual(days, [DayOfWeek.MONDAY, DayOfWeek.FRIDAY])

    def test_doctor_changes_only_own_profile(self) -> None:
        self.client.force_authenticate(self.doctor_user)

        own = self.client.patch(
            reverse("doctor-detail", args=[self.doctor.pk]),
            {"bio": "New bio"},
        )
        other = self.client.patch(
            reverse("doctor-detail", args=[self.other_doctor.pk]),
            {"bio": "Hack"},
        )

        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.data["bio"], "New bio")
        self.assertEqual(other.status_code, 403)

    def test_only_admin_creates_profile_for_doctor_user(self) -> None:
        data = {
            "user": self.free_doctor_user.pk,
            "specialization": self.therapy.pk,
            "license_number": " lic-9 ",
            "experience_years": 2,
            "consultation_price": "4000.00",
        }
        self.client.force_authenticate(self.doctor_user)
        forbidden = self.client.post(reverse("doctor-list"), data)
        self.client.force_authenticate(self.admin)
        created = self.client.post(reverse("doctor-list"), data)
        patient_data = {**data, "user": self.patient.pk}
        not_doctor = self.client.post(reverse("doctor-list"), patient_data)

        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["license_number"], "LIC-9")
        self.assertEqual(not_doctor.status_code, 400)


class DoctorScheduleApiTests(DoctorTestsBase):
    def schedule_data(self, **changes) -> dict:
        data = {
            "doctor": self.doctor.pk,
            "day_of_week": DayOfWeek.TUESDAY,
            "start_time": "09:00",
            "end_time": "13:00",
        }
        data.update(changes)
        return data

    @mock.patch("apps.doctor.services.notify_schedule_changed.delay")
    def test_doctor_adds_hours_and_gets_email_task(self, delay) -> None:
        self.client.force_authenticate(self.doctor_user)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("schedule-list"), self.schedule_data()
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["day_label"], "Tuesday")
        delay.assert_called_once_with(self.doctor.pk)

    def test_overlap_and_wrong_order_are_rejected(self) -> None:
        self.client.force_authenticate(self.doctor_user)

        overlap = self.client.post(
            reverse("schedule-list"),
            self.schedule_data(
                day_of_week=DayOfWeek.MONDAY,
                start_time="12:00",
                end_time="15:00",
            ),
        )
        wrong_order = self.client.post(
            reverse("schedule-list"),
            self.schedule_data(start_time="15:00", end_time="10:00"),
        )

        self.assertEqual(overlap.status_code, 400)
        self.assertEqual(wrong_order.status_code, 400)

    def test_doctor_cannot_manage_other_schedule(self) -> None:
        self.client.force_authenticate(self.other_doctor_user)

        create = self.client.post(
            reverse("schedule-list"), self.schedule_data()
        )
        delete = self.client.delete(
            reverse("schedule-detail", args=[self.schedule.pk])
        )

        self.assertEqual(create.status_code, 400)
        self.assertEqual(delete.status_code, 403)

    def test_patient_cannot_write(self) -> None:
        self.client.force_authenticate(self.patient)

        response = self.client.post(
            reverse("schedule-list"), self.schedule_data()
        )

        self.assertEqual(response.status_code, 403)

    def test_translated_day_label(self) -> None:
        response = self.client.get(
            reverse("schedule-detail", args=[self.schedule.pk]),
            HTTP_ACCEPT_LANGUAGE="ru",
        )

        self.assertEqual(response.data["day_label"], "Понедельник")


@override_settings(CACHES=LOCMEM_CACHE)
class DoctorTasksTests(DoctorTestsBase):
    def test_weekly_summary_counts_next_week_visits(self) -> None:
        today = date.today()
        next_monday = today + timedelta(days=7 - today.weekday())
        Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            date=next_monday,
            time=time(9, 0),
            reason="Check-up",
        )

        sent = send_weekly_schedule_summaries()

        self.assertEqual(sent, 2)
        own = [m for m in mail.outbox if m.to == ["doctor@test.kz"]][0]
        self.assertIn("1", own.body)
        self.assertIn("Monday: 09:00-13:00", own.body)


@override_settings(CACHES=LOCMEM_CACHE)
class SeedDoctorsTests(DoctorTestsBase):
    def test_seed_twice_does_not_duplicate(self) -> None:
        call_command("seed_doctors", stdout=None)
        call_command("seed_doctors", stdout=None)

        self.assertTrue(
            DoctorProfile.objects.filter(user=self.free_doctor_user).exists()
        )
        self.assertEqual(DoctorProfile.objects.count(), 3)
        self.assertEqual(
            DoctorSchedule.objects.filter(
                doctor__user=self.free_doctor_user
            ).count(),
            5,
        )
