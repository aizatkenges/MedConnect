"""Admin panel of the doctor app."""

from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count, QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .caches import SpecializationListCache
from .models import DoctorProfile, DoctorSchedule, Specialization
from .tasks import notify_schedule_changed


@admin.register(Specialization)
class SpecializationAdmin(admin.ModelAdmin):
    """Admin page of the specializations."""

    list_display = ("id", "name", "doctors_count")
    list_display_links = ("id", "name")
    search_fields = ("name", "description")
    ordering = ("name",)

    def get_queryset(self, request: HttpRequest) -> QuerySet[Specialization]:
        """Count the doctors of every row with one query."""
        return (
            super()
            .get_queryset(request)
            .annotate(doctors_count=Count("doctors"))
        )

    @admin.display(description=_("Doctors"), ordering="doctors_count")
    def doctors_count(self, obj: Specialization) -> int:
        """Return the number of doctors in the specialization."""
        return obj.doctors_count

    def delete_queryset(
        self, request: HttpRequest, queryset: QuerySet[Specialization]
    ) -> None:
        """Clear the cache also after the bulk delete."""
        super().delete_queryset(request, queryset)
        transaction.on_commit(SpecializationListCache.delete)


class DoctorScheduleInline(admin.TabularInline):
    """Edit the working hours on the page of the doctor."""

    model = DoctorSchedule
    extra = 0
    fields = ("day_of_week", "start_time", "end_time")


@admin.register(DoctorProfile)
class DoctorProfileAdmin(admin.ModelAdmin):
    """Admin page of the doctor profiles."""

    list_display = (
        "id",
        "__str__",
        "specialization",
        "license_number",
        "experience_years",
        "consultation_price",
    )
    list_display_links = ("id", "__str__")
    list_select_related = ("user", "specialization")
    list_filter = ("specialization",)
    search_fields = (
        "user__email",
        "user__first_name",
        "user__last_name",
        "license_number",
    )
    autocomplete_fields = ("user", "specialization")
    inlines = (DoctorScheduleInline,)
    actions = ("send_schedule_email",)
    fieldsets = (
        (_("Doctor"), {"fields": ("user", "specialization")}),
        (
            _("Professional information"),
            {
                "fields": (
                    "license_number",
                    "experience_years",
                    "consultation_price",
                    "bio",
                )
            },
        ),
    )

    @admin.action(description=_("Send working hours to selected doctors"))
    def send_schedule_email(
        self, request: HttpRequest, queryset: QuerySet[DoctorProfile]
    ) -> None:
        """Queue an e-mail with the working hours for every doctor."""
        doctor_ids = list(queryset.values_list("pk", flat=True))
        for doctor_id in doctor_ids:
            notify_schedule_changed.delay(doctor_id)
        message = ngettext(
            "%(count)d e-mail queued.",
            "%(count)d e-mails queued.",
            len(doctor_ids),
        ) % {"count": len(doctor_ids)}
        self.message_user(request, message, messages.SUCCESS)


@admin.register(DoctorSchedule)
class DoctorScheduleAdmin(admin.ModelAdmin):
    """Admin page of the working hours."""

    list_display = ("id", "doctor", "day_of_week", "start_time", "end_time")
    list_select_related = ("doctor__user",)
    list_filter = ("day_of_week", "doctor__specialization")
    search_fields = (
        "doctor__user__first_name",
        "doctor__user__last_name",
        "doctor__license_number",
    )
    autocomplete_fields = ("doctor",)
    ordering = ("doctor", "day_of_week", "start_time")
