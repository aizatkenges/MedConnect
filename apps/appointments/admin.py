from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from .models import Appointment
from .services import invalidate_slots_cache


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'patient',
        'doctor',
        'date',
        'time',
        'status',
        'created_at',
    )
    list_display_links = ('id', 'patient')
    list_filter = ('status', 'date', 'doctor')
    search_fields = (
        'patient__email',
        'patient__first_name',
        'patient__last_name',
        'doctor__user__first_name',
        'doctor__user__last_name',
        'reason',
    )
    list_select_related = ('patient', 'doctor__user')
    list_editable = ('status',)
    date_hierarchy = 'date'
    ordering = ('-date', '-time')
    readonly_fields = ('created_at',)
    actions = ('mark_confirmed', 'mark_completed', 'mark_cancelled')

    fieldsets = (
        ('Participants', {'fields': ('patient', 'doctor')}),
        ('Schedule', {'fields': ('date', 'time')}),
        ('Details', {'fields': ('reason', 'status', 'created_at')}),
    )

    def _set_status(
        self,
        request: HttpRequest,
        queryset: QuerySet,
        status: str,
        label: str,
    ) -> None:
        """Change the status of many appointments in one SQL query.

        queryset.update() sends no signals, so the cached slots of the
        affected doctors and dates are cleared by hand after the update.
        """
        slots = list(
            queryset.order_by().values_list('doctor_id', 'date').distinct()
        )
        updated = queryset.update(status=status)
        for doctor_id, day in slots:
            invalidate_slots_cache(doctor_id, day)
        self.message_user(request, f'{updated} {label}.', messages.SUCCESS)

    @admin.action(description='Mark selected as confirmed')
    def mark_confirmed(self, request: HttpRequest, queryset: QuerySet) -> None:
        self._set_status(
            request, queryset, Appointment.Status.CONFIRMED, 'confirmed'
        )

    @admin.action(description='Mark selected as completed')
    def mark_completed(self, request: HttpRequest, queryset: QuerySet) -> None:
        self._set_status(
            request, queryset, Appointment.Status.COMPLETED, 'completed'
        )

    @admin.action(description='Mark selected as cancelled')
    def mark_cancelled(self, request: HttpRequest, queryset: QuerySet) -> None:
        self._set_status(
            request, queryset, Appointment.Status.CANCELLED, 'cancelled'
        )
