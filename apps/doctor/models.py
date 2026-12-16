"""Models of the doctor app: specializations, doctors and schedules."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.utils.translation import gettext_lazy as _

from apps.users.models import Role

SPECIALIZATION_NAME_MAX_LENGTH = 100
LICENSE_NUMBER_MAX_LENGTH = 100
DAY_OF_WEEK_MAX_LENGTH = 20
PRICE_MAX_DIGITS = 10
PRICE_DECIMAL_PLACES = 2
MIN_CONSULTATION_PRICE = Decimal("0")
MAX_EXPERIENCE_YEARS = 70


class DayOfWeek(models.TextChoices):
    """Days of the week; the value matches date.strftime("%A").lower()."""

    MONDAY = "monday", _("Monday")
    TUESDAY = "tuesday", _("Tuesday")
    WEDNESDAY = "wednesday", _("Wednesday")
    THURSDAY = "thursday", _("Thursday")
    FRIDAY = "friday", _("Friday")
    SATURDAY = "saturday", _("Saturday")
    SUNDAY = "sunday", _("Sunday")


def weekday_order() -> Case:
    """Return an expression that sorts days Monday first, not A-Z."""
    return Case(
        *[
            When(day_of_week=day, then=Value(number))
            for number, day in enumerate(DayOfWeek.values)
        ],
        output_field=IntegerField(),
    )


class Specialization(models.Model):
    """Medical field of a doctor, for example Cardiology."""

    name = models.CharField(
        max_length=SPECIALIZATION_NAME_MAX_LENGTH,
        unique=True,
        verbose_name=_("Name"),
        help_text=_("Unique name of the medical field."),
    )
    description = models.TextField(
        blank=True,
        verbose_name=_("Description"),
    )

    class Meta:
        """Meta options of the Specialization model."""

        ordering = ["name"]
        verbose_name = _("Specialization")
        verbose_name_plural = _("Specializations")

    def __str__(self) -> str:
        """Return the name of the specialization."""
        return self.name


class DoctorProfile(models.Model):
    """Work profile of a user with the doctor role.

    Business rule: only a user with the doctor role can have a profile,
    and every user has at most one profile.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="doctor_profile",
        verbose_name=_("User"),
        help_text=_("Account of the doctor, the role must be doctor."),
    )
    specialization = models.ForeignKey(
        Specialization,
        on_delete=models.PROTECT,
        related_name="doctors",
        verbose_name=_("Specialization"),
    )
    license_number = models.CharField(
        max_length=LICENSE_NUMBER_MAX_LENGTH,
        unique=True,
        verbose_name=_("License number"),
    )
    experience_years = models.PositiveIntegerField(
        validators=[MinValueValidator(0)],
        verbose_name=_("Experience in years"),
    )
    bio = models.TextField(
        blank=True,
        verbose_name=_("Biography"),
    )
    consultation_price = models.DecimalField(
        max_digits=PRICE_MAX_DIGITS,
        decimal_places=PRICE_DECIMAL_PLACES,
        validators=[MinValueValidator(MIN_CONSULTATION_PRICE)],
        verbose_name=_("Consultation price"),
        help_text=_("Price of one 30-minute visit in tenge."),
    )

    class Meta:
        """Meta options of the DoctorProfile model."""

        ordering = ["user__last_name", "user__first_name"]
        verbose_name = _("Doctor profile")
        verbose_name_plural = _("Doctor profiles")
        constraints = [
            models.CheckConstraint(
                condition=Q(consultation_price__gte=MIN_CONSULTATION_PRICE),
                name="doctor_price_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(experience_years__lte=MAX_EXPERIENCE_YEARS),
                name="doctor_experience_realistic",
            ),
        ]

    def __str__(self) -> str:
        """Return the full name of the doctor."""
        return f"{self.user.first_name} {self.user.last_name}".strip()

    def clean(self) -> None:
        """Check that the linked user has the doctor role."""
        super().clean()
        if self.user_id and self.user.role != Role.DOCTOR:
            raise ValidationError(
                {"user": _("Selected user is not a doctor.")}
            )


class DoctorSchedule(models.Model):
    """Working hours of a doctor on one day of the week.

    Business rules: the start time is earlier than the end time, and the
    working hours of one doctor on one day do not overlap.
    """

    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name="schedules",
        verbose_name=_("Doctor"),
    )
    day_of_week = models.CharField(
        max_length=DAY_OF_WEEK_MAX_LENGTH,
        choices=DayOfWeek.choices,
        verbose_name=_("Day of the week"),
    )
    start_time = models.TimeField(verbose_name=_("Start time"))
    end_time = models.TimeField(verbose_name=_("End time"))

    class Meta:
        """Meta options of the DoctorSchedule model."""

        ordering = ["doctor", "day_of_week", "start_time"]
        verbose_name = _("Doctor schedule")
        verbose_name_plural = _("Doctor schedules")
        indexes = [
            models.Index(
                fields=["doctor", "day_of_week"],
                name="schedule_doctor_day_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(start_time__lt=F("end_time")),
                name="schedule_start_before_end",
            ),
        ]

    def __str__(self) -> str:
        """Return the doctor, the day and the hours."""
        return (
            f"{self.doctor} - {self.get_day_of_week_display()} "
            f"{self.start_time:%H:%M}-{self.end_time:%H:%M}"
        )

    def overlapping(self) -> models.QuerySet["DoctorSchedule"]:
        """Return other schedules of the doctor that overlap this one."""
        return DoctorSchedule.objects.filter(
            doctor_id=self.doctor_id,
            day_of_week=self.day_of_week,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        ).exclude(pk=self.pk)

    def clean(self) -> None:
        """Check the time order and that the hours do not overlap."""
        super().clean()
        if self.start_time and self.end_time:
            if self.start_time >= self.end_time:
                raise ValidationError(
                    {"end_time": _("End time must be later than start time.")}
                )
            if self.doctor_id and self.overlapping().exists():
                raise ValidationError(
                    _("These working hours overlap another schedule.")
                )
