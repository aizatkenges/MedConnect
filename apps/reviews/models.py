
"""Review model for completed appointments."""

from __future__ import annotations

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

MIN_RATING = 1
MAX_RATING = 5


class Review(models.Model):
    """Stores a patient's review of a completed appointment."""

    appointment = models.ForeignKey(
        "appointments.Appointment",
        on_delete=models.CASCADE,
        related_name="reviews",
        verbose_name=_("Appointment"),
    )
    rating = models.IntegerField(
        validators=[
            MinValueValidator(MIN_RATING),
            MaxValueValidator(MAX_RATING),
        ],
        verbose_name=_("Rating"),
    )
    comment = models.TextField(
        blank=True,
        verbose_name=_("Comment"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created at"),
    )

    class Meta:
        """Model configuration and database constraints."""

        ordering = ["-created_at"]
        verbose_name = _("Review")
        verbose_name_plural = _("Reviews")
        constraints = [
            models.UniqueConstraint(
                fields=["appointment"],
                name="unique_review_per_appointment",
            )
        ]

    def __str__(self) -> str:
        """Return a readable review representation."""
        return (
            f"Review #{self.pk} for appointment "
            f"{self.appointment_id}: {self.rating}/{MAX_RATING}"
        )
