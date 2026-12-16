"""Tests of the users app: JWT, profile, Redis, Celery and languages."""

from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.users.caches import PreferredLanguageCache
from apps.users.models import ANONYMIZED_EMAIL_DOMAIN, Role, User
from apps.users.tasks import (
    anonymize_deleted_users,
    send_account_deleted_email,
    send_welcome_email,
)
from apps.users.tokens import ACCESS_TOKEN_HEADER, REFRESH_TOKEN_HEADER

# Tests do not need a running Redis: the cache lives in memory.
LOCMEM_CACHE = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
PASSWORD = "testpass12345"

REGISTER_URL = "/api/v1/users/register"
LOGIN_URL = "/api/v1/users/login"
REFRESH_URL = "/api/v1/users/token/refresh"
ME_URL = "/api/v1/users/me"
LIST_URL = "/api/v1/users/"
WELCOME_EMAIL_DELAY = "apps.users.services.send_welcome_email.delay"


@override_settings(CACHES=LOCMEM_CACHE)
class UsersBaseTestCase(TestCase):
    """Common data: one patient and one admin."""

    def setUp(self) -> None:
        """Create the users and clear the rate limit counters."""
        cache.clear()
        self.client = APIClient()
        self.patient: User = User.objects.create_user(
            email="patient@test.kz",
            password=PASSWORD,
            first_name="Dana",
            last_name="Serikova",
            role=Role.PATIENT,
            preferred_language="en",
        )
        self.admin: User = User.objects.create_user(
            email="admin@test.kz",
            password=PASSWORD,
            role=Role.ADMIN,
        )

    def login(self, email: str, password: str = PASSWORD) -> object:
        """Send the login request."""
        return self.client.post(
            LOGIN_URL, {"email": email, "password": password}, format="json"
        )

    def authorize(self, user: User) -> str:
        """Log in and put the access token into the client."""
        response = self.login(user.email)
        access: str = response.headers[ACCESS_TOKEN_HEADER]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return access


class LoginTests(UsersBaseTestCase):
    """POST /api/v1/users/login."""

    def test_login_returns_tokens_in_headers(self) -> None:
        """The tokens are in the headers, the body has no tokens."""
        response = self.login("patient@test.kz")

        self.assertEqual(response.status_code, 200)
        self.assertIn(ACCESS_TOKEN_HEADER, response.headers)
        self.assertIn(REFRESH_TOKEN_HEADER, response.headers)
        self.assertEqual(response.data["email"], "patient@test.kz")
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)

    def test_login_email_is_not_case_sensitive(self) -> None:
        """PATIENT@TEST.KZ is the same user as patient@test.kz."""
        response = self.login("PATIENT@Test.kz")

        self.assertEqual(response.status_code, 200)

    def test_login_errors_have_one_message(self) -> None:
        """Wrong password, unknown email and inactive user look the same."""
        self.patient.is_active = False
        self.patient.save()

        wrong_password = self.login("admin@test.kz", "wrongpass123")
        unknown_email = self.login("nobody@test.kz")
        inactive_user = self.login("patient@test.kz")

        for response in (wrong_password, unknown_email, inactive_user):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data, wrong_password.data)

    def test_login_rate_limit(self) -> None:
        """The 6th login in one minute from one IP gets 429."""
        for _ in range(5):
            self.assertEqual(self.login("patient@test.kz").status_code, 200)

        self.assertEqual(self.login("patient@test.kz").status_code, 429)


class RefreshTests(UsersBaseTestCase):
    """POST /api/v1/users/token/refresh."""

    def test_refresh_returns_new_access_in_header(self) -> None:
        """A valid refresh token gives a new access token."""
        refresh: str = self.login("patient@test.kz").headers[
            REFRESH_TOKEN_HEADER
        ]

        response = self.client.post(
            REFRESH_URL, {"refresh": refresh}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(ACCESS_TOKEN_HEADER, response.headers)
        self.assertNotIn("access", response.data)

    def test_refresh_with_bad_token(self) -> None:
        """A broken refresh token gets 401."""
        response = self.client.post(
            REFRESH_URL, {"refresh": "not-a-token"}, format="json"
        )

        self.assertEqual(response.status_code, 401)

    def test_refresh_rate_limit(self) -> None:
        """The 11th refresh in one minute from one IP gets 429."""
        for _ in range(10):
            self.client.post(REFRESH_URL, {"refresh": "x"}, format="json")

        response = self.client.post(
            REFRESH_URL, {"refresh": "x"}, format="json"
        )

        self.assertEqual(response.status_code, 429)


class MeTests(UsersBaseTestCase):
    """GET and PATCH /api/v1/users/me."""

    def test_me_without_token(self) -> None:
        """An anonymous request gets 401."""
        self.assertEqual(self.client.get(ME_URL).status_code, 401)

    def test_me_returns_own_account(self) -> None:
        """The response has the data of the logged in user."""
        self.authorize(self.patient)

        response = self.client.get(ME_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], self.patient.pk)

    def test_patch_me_ignores_protected_fields(self) -> None:
        """Email, role and is_staff can not be changed through me."""
        self.authorize(self.patient)

        response = self.client.patch(
            ME_URL,
            {
                "first_name": "Aruzhan",
                "email": "hacker@test.kz",
                "role": Role.ADMIN,
                "is_staff": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.first_name, "Aruzhan")
        self.assertEqual(self.patient.email, "patient@test.kz")
        self.assertEqual(self.patient.role, Role.PATIENT)
        self.assertFalse(self.patient.is_staff)

    def test_patch_me_clears_language_cache(self) -> None:
        """After a new language the old value is removed from Redis."""
        self.authorize(self.patient)
        PreferredLanguageCache.set(self.patient.pk, "en")

        self.client.patch(ME_URL, {"preferred_language": "kk"}, format="json")

        self.assertIsNone(
            cache.get(PreferredLanguageCache.make_key(self.patient.pk))
        )
        self.assertEqual(PreferredLanguageCache.get(self.patient.pk), "kk")


class UserListTests(UsersBaseTestCase):
    """GET /api/v1/users/ (only for admins)."""

    def test_patient_can_not_see_list(self) -> None:
        """A patient gets 403."""
        self.authorize(self.patient)

        self.assertEqual(self.client.get(LIST_URL).status_code, 403)

    def test_admin_list_is_paginated(self) -> None:
        """The shared paginator adds count, total_pages and results."""
        self.authorize(self.admin)

        response = self.client.get(LIST_URL, {"page_size": 1})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(response.data["total_pages"], 2)
        self.assertEqual(len(response.data["results"]), 1)

    def test_admin_list_filter_by_role(self) -> None:
        """?role=patient returns only patients."""
        self.authorize(self.admin)

        response = self.client.get(LIST_URL, {"role": Role.PATIENT})

        emails = [user["email"] for user in response.data["results"]]
        self.assertEqual(emails, ["patient@test.kz"])


class LanguageTests(UsersBaseTestCase):
    """Redis cache of the language and the language middleware."""

    def test_cached_language_does_not_use_database(self) -> None:
        """When the language is in Redis, there are no SQL queries."""
        PreferredLanguageCache.set(self.patient.pk, "ru")

        with self.assertNumQueries(0):
            language = PreferredLanguageCache.get(self.patient.pk)

        self.assertEqual(language, "ru")

    def test_middleware_takes_language_from_cache(self) -> None:
        """The response language comes from Redis, not from the table."""
        self.authorize(self.patient)
        # In the table the language is "en", in the cache it is "kk".
        PreferredLanguageCache.set(self.patient.pk, "kk")

        response = self.client.get(ME_URL)

        self.assertEqual(response.headers["Content-Language"], "kk")


class CeleryTaskTests(UsersBaseTestCase):
    """Celery tasks are called directly, the emails go to mail.outbox."""

    def test_register_queues_welcome_email(self) -> None:
        """Registration puts the welcome email task in the queue."""
        with (
            mock.patch(WELCOME_EMAIL_DELAY) as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                REGISTER_URL,
                {
                    "email": "New@Test.kz",
                    "password": PASSWORD,
                    "first_name": "Madina",
                    "last_name": "Bekova",
                    "phone": "+77011234567",
                    "role": Role.PATIENT,
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        new_user = User.objects.get(email="new@test.kz")
        delay.assert_called_once_with(new_user.pk)

    def test_welcome_email(self) -> None:
        """The task sends one email to the user."""
        self.assertTrue(send_welcome_email(self.patient.pk))

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["patient@test.kz"])

    def test_account_deleted_email(self) -> None:
        """The task sends the confirmation of the deletion."""
        send_account_deleted_email("patient@test.kz", "Dana Serikova", "ru")

        self.assertEqual(len(mail.outbox), 1)

    def test_anonymize_deleted_users(self) -> None:
        """Users deleted long ago lose their personal data."""
        self.patient.delete()
        User.all_objects.filter(pk=self.patient.pk).update(
            deleted_at=timezone.now() - timedelta(days=365)
        )

        self.assertEqual(anonymize_deleted_users(), 1)

        user = User.all_objects.get(pk=self.patient.pk)
        self.assertTrue(user.email.endswith(ANONYMIZED_EMAIL_DOMAIN))
