from datetime import time, timedelta

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.appointments.models import Appointment
from apps.doctor.models import DoctorProfile, Specialization
from apps.users.models import User

from .models import Review
from .tasks import calculate_weekly_doctor_ratings

LOCMEM_CACHE = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}


@override_settings(CACHES=LOCMEM_CACHE)
class ReviewAPITests(APITestCase):
    def setUp(self) -> None:
        self.patient = User.objects.create_user(
            "p@test.kz", "pass12345", first_name="P", last_name="T",
            role=User.Role.PATIENT,
        )
        self.other = User.objects.create_user(
            "o@test.kz", "pass12345", first_name="O", last_name="T",
            role=User.Role.PATIENT,
        )
        doctor_user = User.objects.create_user(
            "d@test.kz", "pass12345", first_name="D", last_name="T",
            role=User.Role.DOCTOR,
        )
        spec = Specialization.objects.create(name="Cardiology")
        doctor = DoctorProfile.objects.create(
            user=doctor_user, specialization=spec,
            license_number="L-1", experience_years=5, consultation_price=10000,
        )
        self.appointment = Appointment.objects.create(
            patient=self.patient, doctor=doctor,
            date=timezone.localdate() - timedelta(days=1),
            time=time(10, 0), reason="checkup",
            status=Appointment.Status.COMPLETED,
        )
        self.url = reverse("review-list")

    def test_patient_can_create_review(self) -> None:
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            self.url, {"appointment": self.appointment.pk, "rating": 5}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_other_user_cannot_review(self) -> None:
        self.client.force_authenticate(self.other)
        response = self.client.post(
            self.url, {"appointment": self.appointment.pk, "rating": 5}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_rating_out_of_range(self) -> None:
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            self.url, {"appointment": self.appointment.pk, "rating": 6}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_review_rejected(self) -> None:
        Review.objects.create(appointment=self.appointment, rating=4)
        self.client.force_authenticate(self.patient)
        response = self.client.post(
            self.url, {"appointment": self.appointment.pk, "rating": 5}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_doctor_cannot_create_review(self):
        doctor = User.objects.get(email="d@test.kz")
        self.client.force_authenticate(doctor)

        response = self.client.post(
            self.url,
            {"appointment": self.appointment.pk, "rating": 5},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_unauthenticated_user_can_view_reviews(self):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_patient_cannot_update_other_review(self):
        review = Review.objects.create(
            appointment=self.appointment,
            rating=4,
        )
        self.client.force_authenticate(self.other)

        response = self.client.patch(
            reverse("review-detail", args=[review.pk]),
            {"rating": 2},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_patient_cannot_delete_other_review(self):
        review = Review.objects.create(
            appointment=self.appointment,
            rating=4,
        )
        self.client.force_authenticate(self.other)

        response = self.client.delete(
            reverse("review-detail", args=[review.pk]),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_appointment_cannot_be_changed(self):
        review = Review.objects.create(
            appointment=self.appointment,
            rating=4,
        )
        self.client.force_authenticate(self.patient)

        response = self.client.patch(
            reverse("review-detail", args=[review.pk]),
            {"appointment": self.appointment.pk + 100, "rating": 3},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_created_review_is_returned_with_nested_doctor(self):
        self.client.force_authenticate(self.patient)

        response = self.client.post(
            self.url, {"appointment": self.appointment.pk, "rating": 4}
        )

        doctor = response.data["doctor"]
        self.assertEqual(doctor["specialization"], "Cardiology")
        self.assertEqual(response.data["patient_name"], "P")

    def test_weekly_rating_email_for_doctors_with_new_reviews(self):
        Review.objects.create(appointment=self.appointment, rating=4)

        sent = calculate_weekly_doctor_ratings()

        self.assertEqual(sent, 1)
        self.assertEqual(mail.outbox[0].to, ["d@test.kz"])
        self.assertIn("4.00/5", mail.outbox[0].body)

    def test_seed_reviews_twice_does_not_duplicate(self):
        call_command("seed_reviews", stdout=None)
        call_command("seed_reviews", stdout=None)

        self.assertLessEqual(Review.objects.count(), 1)
