from typing import Any, Optional

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db.models import (
    BooleanField,
    CharField,
    DateTimeField,
    EmailField,
    Index,
    Manager,
    Model,
    QuerySet,
    TextChoices,
)
from django.utils import timezone as django_timezone
from django.utils.translation import gettext, gettext_lazy

DELETED_USER_RETENTION_DAYS = 30
ANONYMIZED_EMAIL_DOMAIN = "@anonymized.invalid"


class ActiveManager(Manager):
    """Manager which hides the soft deleted rows."""

    def get_queryset(self) -> QuerySet:
        """Return only the rows where deleted_at is empty."""
        return super().get_queryset().filter(deleted_at__isnull=True)


class AbstractBaseModel(Model):
    """Abstract base model with common fields.

    The User model inherits it, so the table has
    created_at, updated_at and deleted_at (soft delete).
    """

    created_at = DateTimeField(
        auto_now_add=True,
    )
    updated_at = DateTimeField(
        auto_now=True,
    )
    deleted_at = DateTimeField(
        null=True,
        blank=True,
    )

    objects = ActiveManager()
    all_objects = Manager()

    class Meta:
        """Meta class for AbstractBaseModel."""

        abstract = True

    @property
    def is_deleted(self) -> bool:
        """True if the object was soft deleted."""
        return self.deleted_at is not None

    def delete(self, *args: tuple[Any, ...], **kwargs: dict[Any, Any]) -> None:
        """Soft delete the object by setting deleted_at timestamp."""
        self.deleted_at = django_timezone.now()
        self.save(update_fields=["deleted_at"])

    def restore(self) -> None:
        """Return the soft deleted object back."""
        self.deleted_at = None
        self.save(update_fields=["deleted_at"])


class UserManager(ActiveManager, BaseUserManager):
    """Manager of the User table.

    ActiveManager hides the deleted users, so a deleted user
    can not log in and does not appear in the queries.
    """

    def create_user(
        self,
        email: str,
        password: Optional[str] = None,
        **extra_fields: Any,
    ) -> "User":
        """Create a user with a hashed password."""
        if not email:
            raise ValidationError(
                message=gettext("Email is required."), code="email_empty"
            )

        user: "User" = self.model(
            email=self.normalize_email(email).lower(),
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        password: Optional[str] = None,
        **extra_fields: Any,
    ) -> "User":
        """Create an admin, used by manage.py createsuperuser."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", Role.ADMIN)
        return self.create_user(email=email, password=password, **extra_fields)


class Role(TextChoices):
    """Roles of the users."""

    PATIENT = "patient", gettext_lazy("Patient")
    DOCTOR = "doctor", gettext_lazy("Doctor")
    ADMIN = "admin", gettext_lazy("Admin")


class User(AbstractBaseUser, PermissionsMixin, AbstractBaseModel):
    """User of the MedConnect clinic.

    Business requirement: one user table for everybody, the role
    decides what the person can do in the API:
        patient - books appointments and leaves reviews
        doctor  - confirms and completes appointments, writes prescriptions
        admin   - sees everything
    """

    EMAIL_MAX_LENGTH = 150
    NAME_MAX_LENGTH = 50
    PHONE_MAX_LENGTH = 20
    ROLE_MAX_LENGTH = 20
    LANGUAGE_MAX_LENGTH = 10
    DEFAULT_LANGUAGE = "en"
    LANGUAGE_CHOICES = (
        ("en", gettext_lazy("English")),
        ("ru", gettext_lazy("Russian")),
        ("kk", gettext_lazy("Kazakh")),
    )

    Role = Role

    email = EmailField(
        max_length=EMAIL_MAX_LENGTH,
        unique=True,
        verbose_name=gettext_lazy("Email"),
    )
    first_name = CharField(
        max_length=NAME_MAX_LENGTH,
        verbose_name=gettext_lazy("First name"),
    )
    last_name = CharField(
        max_length=NAME_MAX_LENGTH,
        verbose_name=gettext_lazy("Last name"),
    )
    role = CharField(
        max_length=ROLE_MAX_LENGTH,
        choices=Role.choices,
        default=Role.PATIENT,
        verbose_name=gettext_lazy("Role"),
    )
    phone = CharField(
        max_length=PHONE_MAX_LENGTH,
        blank=True,
        validators=[
            RegexValidator(
                regex=r"^\+?\d{10,15}$",
                message=gettext_lazy(
                    "Phone must contain 10-15 digits, "
                    "+ is allowed at the start."
                ),
            )
        ],
        verbose_name=gettext_lazy("Phone"),
    )
    preferred_language = CharField(
        max_length=LANGUAGE_MAX_LENGTH,
        choices=LANGUAGE_CHOICES,
        default=DEFAULT_LANGUAGE,
        verbose_name=gettext_lazy("Preferred language"),
    )
    is_active = BooleanField(
        default=True,
        verbose_name=gettext_lazy("Active"),
    )
    is_staff = BooleanField(
        default=False,
        verbose_name=gettext_lazy("Staff"),
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = [
        "first_name",
        "last_name",
    ]

    class Meta:
        """Meta data of the table."""

        verbose_name = gettext_lazy("User")
        verbose_name_plural = gettext_lazy("Users")
        ordering = ("-id",)
        indexes = [
            Index(fields=("role",), name="user_role_idx"),
        ]

    def __str__(self) -> str:
        return self.email

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Save the email in lower case, so it stays unique after lower()."""
        if self.email:
            self.email = self.email.lower()
        super().save(*args, **kwargs)

    @property
    def full_name(self) -> str:
        """First name and last name together."""
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_patient(self) -> bool:
        """True if the role of the user is patient."""
        return self.role == self.Role.PATIENT

    @property
    def is_doctor(self) -> bool:
        """True if the role of the user is doctor."""
        return self.role == self.Role.DOCTOR

    @property
    def is_clinic_admin(self) -> bool:
        """True if the role of the user is admin."""
        return self.role == self.Role.ADMIN


Role = User.Role
