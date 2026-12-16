"""Filters of the appointments API."""

from django_filters import rest_framework as filters

from .models import Appointment


class AppointmentFilter(filters.FilterSet):
    """Filter appointments by status, doctor, specialization and dates.

    Examples: ?status=pending&date_from=2026-12-01&date_to=2026-12-31
    """

    date_from = filters.DateFilter(field_name="date", lookup_expr="gte")
    date_to = filters.DateFilter(field_name="date", lookup_expr="lte")
    specialization = filters.NumberFilter(
        field_name="doctor__specialization_id"
    )

    class Meta:
        model = Appointment
        fields = ("status", "doctor", "date")
