"""Optimized querysets of the appointments API."""

from django.db.models import (
    BooleanField,
    Case,
    Count,
    IntegerField,
    OuterRef,
    QuerySet,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Appointment


def annotate_appointments(
    queryset: QuerySet[Appointment],
) -> QuerySet[Appointment]:
    """Load related objects and add calculated fields in one SQL query.

    select_related joins the patient, the doctor, the doctor's user and
    the specialization, so the serializer makes no extra queries per row.

    Annotations:
        doctor_active_count: pending and confirmed appointments of the doctor.
        is_upcoming: the appointment is active and not earlier than today.
    """
    doctor_active = (
        Appointment.objects.filter(
            doctor=OuterRef("doctor"),
            status__in=Appointment.ACTIVE_STATUSES,
        )
        .order_by()
        .values("doctor")
        .annotate(total=Count("pk"))
        .values("total")
    )

    return queryset.select_related(
        "patient",
        "doctor__user",
        "doctor__specialization",
    ).annotate(
        doctor_active_count=Coalesce(
            Subquery(doctor_active, output_field=IntegerField()), 0
        ),
        is_upcoming=Case(
            When(
                date__gte=timezone.localdate(),
                status__in=Appointment.ACTIVE_STATUSES,
                then=Value(True),
            ),
            default=Value(False),
            output_field=BooleanField(),
        ),
    )
