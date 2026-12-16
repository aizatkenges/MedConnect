
"""Admin configuration for reviews."""

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .models import MIN_RATING, Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    """Configure review management in Django admin."""

    list_display = (
        "id",
        "appointment",
        "get_doctor",
        "get_patient",
        "rating",
        "created_at",
    )
    list_display_links = ("id", "appointment")
    list_filter = ("rating", "created_at", "appointment__doctor")
    search_fields = (
        "comment",
        "appointment__patient__email",
        "appointment__doctor__user__email",
    )
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    readonly_fields = ("created_at",)
    raw_id_fields = ("appointment",)
    list_per_page = 25
    actions = ["delete_low_rated"]

    def get_queryset(self, request: HttpRequest) -> QuerySet[Review]:
        """Optimize the queryset for displaying reviews."""
        return (
            super()
            .get_queryset(request)
            .select_related(
                "appointment__patient",
                "appointment__doctor__user",
            )
        )

    @admin.display(description=_("Doctor"), ordering="appointment__doctor")
    def get_doctor(self, obj: Review) -> str:
        """Return the doctor associated with the review."""
        return str(obj.appointment.doctor)

    @admin.display(description=_("Patient"), ordering="appointment__patient")
    def get_patient(self, obj: Review) -> str:
        """Return the patient who wrote the review."""
        return str(obj.appointment.patient)

    @admin.action(description=_("Delete selected reviews with rating 1"))
    def delete_low_rated(
        self, request: HttpRequest, queryset: QuerySet[Review]
    ) -> None:
        """Delete the selected reviews with the lowest rating."""
        deleted, _counts = queryset.filter(rating=MIN_RATING).delete()
        message = ngettext(
            "%(count)d review deleted.",
            "%(count)d reviews deleted.",
            deleted,
        ) % {"count": deleted}
        self.message_user(request, message, messages.SUCCESS)
