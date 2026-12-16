from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from .models import Appointment
from .services import invalidate_slots_cache


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    """Admin of appointments with bulk status actions."""

    list_display = (
        "id",
        "patient",
        "doctor",
        "date",
        "time",
        "status",
        "created_at",
    )
    list_display_links = ("id", "patient")
    list_filter = ("status", "date", "doctor")
    search_fields = (
        "patient__email",
        "patient__first_name",
        "patient__last_name",
        "doctor__user__first_name",
        "doctor__user__last_name",
        "reason",
    )
    list_select_related = ("patient", "doctor__user")
    list_editable = ("status",)
    date_hierarchy = "date"
    ordering = ("-date", "-time")
    readonly_fields = ("created_at",)
    actions = ("mark_confirmed", "mark_completed", "mark_cancelled")

    fieldsets = (
        (_("Participants"), {"fields": ("patient", "doctor")}),
        (_("Schedule"), {"fields": ("date", "time")}),
        (_("Details"), {"fields": ("reason", "status", "created_at")}),
    )

    def _set_status(
        self,
        request: HttpRequest,
        queryset: QuerySet,
        status: str,
        message: str,
    ) -> None:
        """Change the status of many appointments in one SQL query.

        queryset.update() sends no signals, so the cached slots of the
        affected doctors and dates are cleared by hand after the update.
        """
        slots = list(
            queryset.order_by().values_list("doctor_id", "date").distinct()
        )
        updated = queryset.update(status=status)
        for doctor_id, day in slots:
            invalidate_slots_cache(doctor_id, day)
        self.message_user(
            request, message % {"count": updated}, messages.SUCCESS
        )

    @admin.action(description=_("Mark selected as confirmed"))
    def mark_confirmed(
        self, request: HttpRequest, queryset: QuerySet
    ) -> None:
        """Confirm the selected appointments."""
        self._set_status(
            request,
            queryset,
            Appointment.Status.CONFIRMED,
            gettext("Appointments confirmed: %(count)d."),
        )

    @admin.action(description=_("Mark selected as completed"))
    def mark_completed(
        self, request: HttpRequest, queryset: QuerySet
    ) -> None:
        """Complete the selected appointments."""
        self._set_status(
            request,
            queryset,
            Appointment.Status.COMPLETED,
            gettext("Appointments completed: %(count)d."),
        )

    @admin.action(description=_("Mark selected as cancelled"))
    def mark_cancelled(
        self, request: HttpRequest, queryset: QuerySet
    ) -> None:
        """Cancel the selected appointments."""
        self._set_status(
            request,
            queryset,
            Appointment.Status.CANCELLED,
            gettext("Appointments cancelled: %(count)d."),
        )
