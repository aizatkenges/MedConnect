import datetime
from unittest import mock

from django.contrib import admin
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from rest_framework.test import APIClient

from apps.doctor.models import DoctorProfile, DoctorSchedule, Specialization
from apps.users.models import User

from .admin import AppointmentAdmin
from .models import Appointment
from .serializers import AppointmentCreateSerializer
from .services import get_available_slots
from .tasks import (
    notify_doctor_new_appointment,
    send_appointment_reminders,
    send_appointment_status_email,
)

LOCMEM_CACHE = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
WEEKDAYS = (
    "Monday", "Tuesday", "Wednesday", "Thursday",
    "Friday", "Saturday", "Sunday",
)


@override_settings(CACHES=LOCMEM_CACHE)
class AppointmentTests(TestCase):
    """Model level tests: statuses and the double booking constraint."""

    def setUp(self) -> None:
        self.patient = User.objects.create_user(
            email='p@test.kz', password='pass12345', role='patient'
        )
        doc_user = User.objects.create_user(
            email='d@test.kz', password='pass12345', role='doctor'
        )
        self.doctor = DoctorProfile.objects.create(
            user=doc_user,
            specialization=Specialization.objects.create(name='Cardiology'),
            license_number='LIC-001',
            experience_years=5,
            consultation_price=100,
        )

    def _make(self, **kwargs) -> Appointment:
        data = {
            "patient": self.patient,
            "doctor": self.doctor,
            "date": datetime.date(2026, 11, 1),
            "time": datetime.time(10, 0),
            "reason": "Checkup",
        }
        data.update(kwargs)
        return Appointment.objects.create(**data)

    def test_default_status_is_pending(self) -> None:
        self.assertEqual(self._make().status, Appointment.Status.PENDING)

    def test_status_transitions(self) -> None:
        appt = self._make()
        appt.confirm()
        self.assertEqual(appt.status, 'confirmed')
        appt.complete()
        self.assertEqual(appt.status, 'completed')

    def test_double_booking_blocked(self) -> None:
        self._make()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._make()

    def test_slot_free_after_cancel(self) -> None:
        self._make().cancel()
        self._make()


@override_settings(CACHES=LOCMEM_CACHE)
class AppointmentBaseTestCase(TestCase):
    """Shared data: users, one doctor who works every day 09:00-17:00."""

    def setUp(self) -> None:
        cache.clear()
        self.client = APIClient()
        self.tomorrow = datetime.date.today() + datetime.timedelta(days=1)

        self.patient = User.objects.create_user(
            email="patient@test.kz", password="pass12345",
            first_name="Dana", last_name="Patient", role="patient",
        )
        self.other_patient = User.objects.create_user(
            email="patient2@test.kz", password="pass12345",
            first_name="Ali", last_name="Other", role="patient",
        )
        self.doctor_user = User.objects.create_user(
            email="doctor@test.kz", password="pass12345",
            first_name="Aibek", last_name="Doctor", role="doctor",
        )
        self.other_doctor_user = User.objects.create_user(
            email="doctor2@test.kz", password="pass12345",
            first_name="Sara", last_name="Doctor", role="doctor",
        )
        self.admin = User.objects.create_user(
            email="admin@test.kz", password="pass12345",
            first_name="Admin", last_name="Root", role="admin",
        )

        spec = Specialization.objects.create(name="Cardiology")
        self.doctor = DoctorProfile.objects.create(
            user=self.doctor_user, specialization=spec,
            license_number="LIC-1", experience_years=5,
            consultation_price=100,
        )
        self.other_doctor = DoctorProfile.objects.create(
            user=self.other_doctor_user, specialization=spec,
            license_number="LIC-2", experience_years=3,
            consultation_price=80,
        )
        for doctor in (self.doctor, self.other_doctor):
            for day in WEEKDAYS:
                DoctorSchedule.objects.create(
                    doctor=doctor, day_of_week=day,
                    start_time=datetime.time(9, 0),
                    end_time=datetime.time(17, 0),
                )

    def make_appointment(self, **kwargs) -> Appointment:
        data = {
            "patient": self.patient,
            "doctor": self.doctor,
            "date": self.tomorrow,
            "time": datetime.time(10, 0),
            "reason": "Checkup",
        }
        data.update(kwargs)
        return Appointment.objects.create(**data)

    def booking_data(self, **kwargs) -> dict:
        data = {
            "doctor": self.doctor.pk,
            "date": self.tomorrow.isoformat(),
            "time": "10:00:00",
            "reason": "Headache",
        }
        data.update(kwargs)
        return data


class AppointmentAPITests(AppointmentBaseTestCase):
    """CRUD, permissions and business rules of the REST API."""

    list_url = reverse("appointment-list")

    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch(
            "apps.appointments.views.notify_doctor_new_appointment"
        )
        self.notify_doctor = patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch(
            "apps.appointments.mixins.send_appointment_status_email"
        )
        self.status_email = patcher.start()
        self.addCleanup(patcher.stop)

    # --- create -------------------------------------------------------
    def test_patient_can_book(self) -> None:
        self.client.force_authenticate(self.patient)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.list_url, self.booking_data(), format="json"
            )
        self.assertEqual(response.status_code, 201)
        appointment = Appointment.objects.get()
        self.assertEqual(appointment.patient, self.patient)
        self.assertEqual(appointment.status, Appointment.Status.PENDING)
        self.notify_doctor.delay.assert_called_once_with(appointment.pk)

    def test_cannot_book_in_the_past(self) -> None:
        self.client.force_authenticate(self.patient)
        past = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        response = self.client.post(
            self.list_url, self.booking_data(date=past), format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("date", response.data)

    def test_cannot_book_outside_working_hours(self) -> None:
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            self.list_url, self.booking_data(time="20:00:00"), format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_cannot_double_book(self) -> None:
        self.make_appointment()
        self.client.force_authenticate(self.other_patient)
        response = self.client.post(
            self.list_url, self.booking_data(), format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_error_message_is_translated(self) -> None:
        self.make_appointment()
        serializer = AppointmentCreateSerializer(data=self.booking_data())
        with translation.override("ru"):
            self.assertFalse(serializer.is_valid())
            self.assertIn("Это время уже занято.", str(serializer.errors))

    def test_doctor_cannot_book(self) -> None:
        self.client.force_authenticate(self.doctor_user)
        response = self.client.post(
            self.list_url, self.booking_data(), format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_anonymous_is_denied(self) -> None:
        response = self.client.get(self.list_url)
        self.assertIn(response.status_code, (401, 403))

    # --- visibility ---------------------------------------------------
    def test_patient_sees_only_own_appointments(self) -> None:
        own = self.make_appointment()
        other = self.make_appointment(
            patient=self.other_patient, time=datetime.time(11, 0)
        )
        self.client.force_authenticate(self.patient)

        response = self.client.get(self.list_url)
        ids = [item["id"] for item in response.data["results"]]
        self.assertEqual(ids, [own.pk])

        detail = self.client.get(
            reverse("appointment-detail", args=[other.pk])
        )
        self.assertEqual(detail.status_code, 404)

    def test_doctor_sees_only_own_appointments(self) -> None:
        mine = self.make_appointment()
        self.make_appointment(
            doctor=self.other_doctor, time=datetime.time(11, 0)
        )
        self.client.force_authenticate(self.doctor_user)
        response = self.client.get(self.list_url)
        self.assertEqual(
            [item["id"] for item in response.data["results"]], [mine.pk]
        )

    def test_filter_by_status(self) -> None:
        self.make_appointment()
        confirmed = self.make_appointment(time=datetime.time(11, 0))
        confirmed.confirm()
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.list_url, {"status": "confirmed"})
        self.assertEqual(
            [i["id"] for i in response.data["results"]], [confirmed.pk]
        )

    def test_filter_by_date_range(self) -> None:
        early = self.make_appointment()
        late = self.make_appointment(
            date=early.date + datetime.timedelta(days=5)
        )
        self.client.force_authenticate(self.admin)
        response = self.client.get(
            self.list_url,
            {"date_from": late.date.isoformat()},
        )
        self.assertEqual(
            [i["id"] for i in response.data["results"]], [late.pk]
        )

    def test_list_is_paginated(self) -> None:
        for hour in (9, 10, 11):
            self.make_appointment(time=datetime.time(hour, 0))
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.list_url, {"page_size": 2})
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(response.data["total_pages"], 2)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertIsNotNone(response.data["next"])
        second = self.client.get(self.list_url, {"page_size": 2, "page": 2})
        self.assertEqual(len(second.data["results"]), 1)

    # --- query optimization -------------------------------------------
    def test_list_uses_constant_number_of_queries(self) -> None:
        for hour in (9, 10, 11, 12, 13):
            self.make_appointment(time=datetime.time(hour, 0))
        self.client.force_authenticate(self.admin)
        # 1 query for the page count + 1 query for the rows with joins
        with self.assertNumQueries(2):
            response = self.client.get(self.list_url)
        self.assertEqual(len(response.data["results"]), 5)

    def test_response_has_nested_and_annotated_fields(self) -> None:
        first = self.make_appointment()
        self.make_appointment(time=datetime.time(11, 0)).confirm()
        past = self.make_appointment(
            date=self.tomorrow - datetime.timedelta(days=5),
            time=datetime.time(12, 0),
        )
        self.client.force_authenticate(self.admin)

        results = self.client.get(self.list_url).data["results"]
        by_id = {item["id"]: item for item in results}

        item = by_id[first.pk]
        self.assertEqual(
            item["doctor_detail"]["specialization"]["name"], "Cardiology"
        )
        self.assertEqual(item["patient_detail"]["full_name"], "Dana Patient")
        self.assertEqual(item["doctor_active_count"], 3)
        self.assertTrue(item["is_upcoming"])
        self.assertFalse(by_id[past.pk]["is_upcoming"])

    def test_action_response_matches_new_status(self) -> None:
        appointment = self.make_appointment()
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            reverse("appointment-cancel", args=[appointment.pk])
        )
        self.assertEqual(response.data["status"], "cancelled")
        self.assertFalse(response.data["is_upcoming"])
        self.assertEqual(response.data["doctor_active_count"], 0)

    # --- status actions -----------------------------------------------
    def test_doctor_confirms_and_completes(self) -> None:
        appointment = self.make_appointment()
        self.client.force_authenticate(self.doctor_user)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("appointment-confirm", args=[appointment.pk])
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "confirmed")
        self.status_email.delay.assert_called_once_with(appointment.pk)

        response = self.client.post(
            reverse("appointment-complete", args=[appointment.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "completed")

    def test_patient_cannot_confirm(self) -> None:
        appointment = self.make_appointment()
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            reverse("appointment-confirm", args=[appointment.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_other_doctor_cannot_confirm(self) -> None:
        appointment = self.make_appointment()
        self.client.force_authenticate(self.other_doctor_user)
        response = self.client.post(
            reverse("appointment-confirm", args=[appointment.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_invalid_transition_is_rejected(self) -> None:
        appointment = self.make_appointment()  # pending
        self.client.force_authenticate(self.doctor_user)
        response = self.client.post(
            reverse("appointment-complete", args=[appointment.pk])
        )
        self.assertEqual(response.status_code, 400)
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, Appointment.Status.PENDING)

    def test_cancel_frees_the_slot(self) -> None:
        appointment = self.make_appointment()
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            reverse("appointment-cancel", args=[appointment.pk])
        )
        self.assertEqual(response.status_code, 200)

        self.client.force_authenticate(self.other_patient)
        response = self.client.post(
            self.list_url, self.booking_data(), format="json"
        )
        self.assertEqual(response.status_code, 201)

    def test_patient_cannot_edit_confirmed_appointment(self) -> None:
        appointment = self.make_appointment()
        appointment.confirm()
        self.client.force_authenticate(self.patient)
        response = self.client.patch(
            reverse("appointment-detail", args=[appointment.pk]),
            {"reason": "Changed"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_only_admin_can_delete(self) -> None:
        appointment = self.make_appointment()
        url = reverse("appointment-detail", args=[appointment.pk])

        self.client.force_authenticate(self.patient)
        self.assertEqual(self.client.delete(url).status_code, 403)

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(url).status_code, 204)

    # --- available slots ----------------------------------------------
    def test_available_slots_hide_taken_slot(self) -> None:
        self.make_appointment()  # 10:00 is taken
        self.client.force_authenticate(self.patient)
        response = self.client.get(
            reverse("appointment-available-slots"),
            {"doctor": self.doctor.pk, "date": self.tomorrow.isoformat()},
        )
        self.assertEqual(response.status_code, 200)
        slots = response.data["slots"]
        self.assertNotIn("10:00", slots)
        self.assertIn("09:30", slots)
        self.assertIn("16:30", slots)
        self.assertNotIn("17:00", slots)

    def test_available_slots_require_params(self) -> None:
        self.client.force_authenticate(self.patient)
        response = self.client.get(reverse("appointment-available-slots"))
        self.assertEqual(response.status_code, 400)

    def test_booking_updates_cached_slots(self) -> None:
        self.client.force_authenticate(self.patient)
        params = {"doctor": self.doctor.pk, "date": self.tomorrow.isoformat()}
        url = reverse("appointment-available-slots")

        self.assertIn("10:00", self.client.get(url, params).data["slots"])
        self.client.post(self.list_url, self.booking_data(), format="json")
        self.assertNotIn("10:00", self.client.get(url, params).data["slots"])

    def test_cannot_book_time_outside_slot_grid(self) -> None:
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            self.list_url, self.booking_data(time="10:10:00"), format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_cannot_book_past_time_today(self) -> None:
        self.client.force_authenticate(self.patient)
        today = datetime.date.today()
        now = datetime.datetime.combine(today, datetime.time(12, 0))
        with mock.patch("apps.appointments.services._now", return_value=now):
            past = self.client.post(
                self.list_url,
                self.booking_data(date=today.isoformat(), time="10:00:00"),
                format="json",
            )
            future = self.client.post(
                self.list_url,
                self.booking_data(date=today.isoformat(), time="13:00:00"),
                format="json",
            )
        self.assertEqual(past.status_code, 400)
        self.assertEqual(future.status_code, 201)

    def test_lost_race_returns_400_not_500(self) -> None:
        self.client.force_authenticate(self.patient)
        with mock.patch.object(
            Appointment.objects, "create", side_effect=IntegrityError
        ):
            response = self.client.post(
                self.list_url, self.booking_data(), format="json"
            )
        self.assertEqual(response.status_code, 400)

    # --- cache consistency --------------------------------------------
    def test_moving_appointment_refreshes_old_date(self) -> None:
        appointment = self.make_appointment()
        self.assertNotIn("10:00", self.slots_for(self.tomorrow))

        appointment.date = self.tomorrow + datetime.timedelta(days=1)
        appointment.save()

        self.assertIn("10:00", self.slots_for(self.tomorrow))

    def test_schedule_change_refreshes_slots(self) -> None:
        self.assertIn("16:30", self.slots_for(self.tomorrow))
        for schedule in DoctorSchedule.objects.filter(doctor=self.doctor):
            schedule.end_time = datetime.time(12, 0)
            schedule.save()
        self.assertNotIn("16:30", self.slots_for(self.tomorrow))

    def test_admin_bulk_cancel_refreshes_slots(self) -> None:
        appointment = self.make_appointment()
        self.assertNotIn("10:00", self.slots_for(self.tomorrow))

        model_admin = AppointmentAdmin(Appointment, admin.site)
        request = RequestFactory().post("/")
        with mock.patch.object(model_admin, "message_user"):
            model_admin.mark_cancelled(
                request, Appointment.objects.filter(pk=appointment.pk)
            )

        self.assertIn("10:00", self.slots_for(self.tomorrow))

    def slots_for(self, day: datetime.date) -> list[str]:
        """Free slots of the main doctor as HH:MM strings."""
        slots = get_available_slots(self.doctor, day)
        return [slot.strftime("%H:%M") for slot in slots]

    # --- rate limit ---------------------------------------------------
    def test_rate_limit_returns_429(self) -> None:
        self.client.force_authenticate(self.patient)
        url = reverse("appointment-available-slots")
        params = {"doctor": self.doctor.pk, "date": self.tomorrow.isoformat()}

        codes = [self.client.get(url, params).status_code for _ in range(11)]
        self.assertEqual(codes[:10], [200] * 10)
        self.assertEqual(codes[10], 429)


class AppointmentLocalizationTests(AppointmentBaseTestCase):
    """Model labels, admin texts and API errors in Russian and Kazakh."""

    def test_model_labels_are_translated(self) -> None:
        with translation.override("ru"):
            self.assertEqual(
                str(Appointment._meta.verbose_name), "Приём"
            )
            self.assertEqual(
                str(Appointment._meta.get_field("doctor").verbose_name),
                "Врач",
            )
            self.assertEqual(
                str(Appointment.Status.CONFIRMED.label), "Подтверждена"
            )
        with translation.override("kk"):
            self.assertEqual(
                str(Appointment._meta.verbose_name_plural),
                "Қабылдаулар",
            )

    def test_admin_texts_are_translated(self) -> None:
        model_admin = AppointmentAdmin(Appointment, admin.site)
        with translation.override("ru"):
            self.assertEqual(str(model_admin.fieldsets[0][0]), "Участники")
            self.assertEqual(
                str(model_admin.mark_cancelled.short_description),
                "Отменить выбранные записи",
            )

    def test_model_validation_error_is_translated(self) -> None:
        appointment = Appointment(
            patient=self.doctor_user,
            doctor=self.doctor,
            date=self.tomorrow,
            time=datetime.time(10, 0),
        )
        with translation.override("ru"):
            with self.assertRaises(ValidationError) as caught:
                appointment.clean()
            message = str(caught.exception.message_dict)
        self.assertIn("не является пациентом", message)

    def test_api_error_follows_accept_language(self) -> None:
        self.client.force_authenticate(self.patient)
        today = datetime.date.today()
        now = datetime.datetime.combine(today, datetime.time(12, 0))
        data = self.booking_data(date=today.isoformat(), time="10:00:00")
        with mock.patch("apps.appointments.services._now", return_value=now):
            russian = self.client.post(
                reverse("appointment-list"),
                data,
                format="json",
                HTTP_ACCEPT_LANGUAGE="ru",
            )
            kazakh = self.client.post(
                reverse("appointment-list"),
                data,
                format="json",
                HTTP_ACCEPT_LANGUAGE="kk",
            )
        self.assertIn("в прошлом", str(russian.data))
        self.assertIn("өткен уақыт", str(kazakh.data))


class AppointmentTaskTests(AppointmentBaseTestCase):
    """Celery tasks called directly (no broker needed)."""

    def test_status_email_goes_to_patient(self) -> None:
        appointment = self.make_appointment()
        appointment.confirm()

        self.assertTrue(send_appointment_status_email(appointment.pk))

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.patient.email])
        self.assertIn("confirmed", message.body)

    def test_status_email_uses_preferred_language(self) -> None:
        self.patient.preferred_language = "ru"
        self.patient.save()
        appointment = self.make_appointment()
        appointment.confirm()

        send_appointment_status_email(appointment.pk)

        message = mail.outbox[0]
        self.assertEqual(message.subject, "Статус вашей записи изменился")
        self.assertIn("подтверждена", message.body)

    def test_status_email_in_kazakh(self) -> None:
        self.patient.preferred_language = "kk"
        self.patient.save()
        appointment = self.make_appointment()
        appointment.cancel()

        send_appointment_status_email(appointment.pk)

        self.assertEqual(
            mail.outbox[0].subject, "Жазылуыңыздың күйі өзгерді"
        )

    def test_doctor_is_notified_about_new_appointment(self) -> None:
        appointment = self.make_appointment()

        self.assertTrue(notify_doctor_new_appointment(appointment.pk))

        message = mail.outbox[0]
        self.assertEqual(message.to, [self.doctor_user.email])
        self.assertIn("Dana Patient", message.body)
        self.assertIn("Checkup", message.body)

    def test_tasks_return_false_for_missing_appointment(self) -> None:
        self.assertFalse(send_appointment_status_email(9999))
        self.assertFalse(notify_doctor_new_appointment(9999))
        self.assertEqual(len(mail.outbox), 0)

    def test_reminders_only_for_confirmed_tomorrow(self) -> None:
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        confirmed = self.make_appointment(date=tomorrow)
        confirmed.confirm()
        # not reminded: still pending
        self.make_appointment(date=tomorrow, time=datetime.time(11, 0))
        # not reminded: not tomorrow
        other_day = self.make_appointment(
            date=tomorrow + datetime.timedelta(days=3),
            time=datetime.time(12, 0),
        )
        other_day.confirm()

        self.assertEqual(send_appointment_reminders(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.patient.email])

    def test_reminder_is_not_sent_twice(self) -> None:
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        self.make_appointment(date=tomorrow).confirm()

        self.assertEqual(send_appointment_reminders(), 1)
        self.assertEqual(send_appointment_reminders(), 0)
        self.assertEqual(len(mail.outbox), 1)
