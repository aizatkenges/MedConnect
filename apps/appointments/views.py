from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.viewsets import ModelViewSet

from apps.common.pagination import StandardResultsSetPagination
from apps.users.decorators import rate_limit
from apps.users.models import Role

from .filters import AppointmentFilter
from .mixins import StatusActionMixin
from .models import Appointment
from .permissions import AppointmentPermission, is_admin
from .queries import annotate_appointments
from .serializers import (
    AppointmentCreateSerializer,
    AppointmentSerializer,
    AvailableSlotsQuerySerializer,
)
from .services import get_available_slots
from .tasks import notify_doctor_new_appointment


class AppointmentViewSet(StatusActionMixin, ModelViewSet):
    """Provides CRUD operations and status actions for appointments."""

    queryset = Appointment.objects.all()

    permission_classes = (AppointmentPermission,)
    filter_backends = (DjangoFilterBackend, SearchFilter, OrderingFilter)
    filterset_class = AppointmentFilter
    pagination_class = StandardResultsSetPagination
    search_fields = ("reason", "doctor__user__last_name")
    ordering_fields = ("date", "time", "created_at")

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Write serializer for create/update, read serializer otherwise."""
        if self.action in ("create", "update", "partial_update"):
            return AppointmentCreateSerializer
        return AppointmentSerializer

    def get_queryset(self) -> QuerySet[Appointment]:
        """Return only appointments visible to the current user."""
        queryset = annotate_appointments(super().get_queryset())
        user = self.request.user

        if not user.is_authenticated:
            return queryset.none()
        if is_admin(user):
            return queryset
        if getattr(user, "role", None) == Role.DOCTOR:
            return queryset.filter(doctor__user=user)
        return queryset.filter(patient=user)

    @rate_limit(scope="user", requests=10, period="minute")
    def create(
        self, request: Request, *args: Any, **kwargs: Any
    ) -> Response:
        """Book an appointment (at most 10 bookings per minute per user)."""
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer: BaseSerializer) -> None:
        """Save the appointment and notify the doctor in the background."""
        appointment = serializer.save()
        transaction.on_commit(
            lambda: notify_doctor_new_appointment.delay(appointment.pk)
        )

    @action(
        methods=("GET",),
        detail=False,
        url_path="available-slots",
        url_name="available-slots",
    )
    @rate_limit(scope="user_or_ip", requests=10, period="minute")
    def available_slots(self, request: Request) -> Response:
        """Return free slots of a doctor: ?doctor=<id>&date=YYYY-MM-DD."""
        query = AvailableSlotsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        doctor = query.validated_data["doctor"]
        day = query.validated_data["date"]
        slots = get_available_slots(doctor, day)

        return Response(
            {
                "doctor": doctor.pk,
                "date": day,
                "slots": [slot.strftime("%H:%M") for slot in slots],
            }
        )
