from django.db import transaction
from django.db.models import QuerySet
from django.utils.translation import gettext as _
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer, ValidationError
from rest_framework.viewsets import ModelViewSet

from .decorators import rate_limit
from .models import Appointment
from .permissions import AppointmentPermission
from .serializers import (
    AppointmentCreateSerializer,
    AppointmentSerializer,
    AvailableSlotsQuerySerializer,
)
from .services import get_available_slots
from .tasks import (
    notify_doctor_new_appointment,
    send_appointment_status_email,
    status_label,
)

ALLOWED_TRANSITIONS = {
    "confirm": (Appointment.Status.PENDING,),
    "complete": (Appointment.Status.CONFIRMED,),
    "cancel": (Appointment.Status.PENDING, Appointment.Status.CONFIRMED),
}


class AppointmentViewSet(ModelViewSet):
    """Provides CRUD operations for appointments."""

    queryset = Appointment.objects.select_related(
        "patient",
        "doctor__user",
        "doctor__specialization",
    )
    permission_classes = (AppointmentPermission,)
    filter_backends = (DjangoFilterBackend, SearchFilter, OrderingFilter)
    filterset_fields = ("status", "doctor", "date")
    search_fields = ("reason", "doctor__user__last_name")
    ordering_fields = ("date", "time", "created_at")

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Write serializer for create/update, read serializer otherwise."""
        if self.action in ("create", "update", "partial_update"):
            return AppointmentCreateSerializer
        return AppointmentSerializer

    def get_queryset(self) -> QuerySet[Appointment]:
        """Return only appointments visible to the current user."""
        queryset = super().get_queryset()
        user = self.request.user

        if not user.is_authenticated:
            return queryset.none()
        if user.is_staff or getattr(user, "role", None) == "admin":
            return queryset
        if getattr(user, "role", None) == "doctor":
            return queryset.filter(doctor__user=user)
        return queryset.filter(patient=user)

    @rate_limit(scope="user", requests=10, period="minute")
    def create(self, request: Request, *args, **kwargs) -> Response:
        """Book an appointment (at most 10 bookings per minute per user)."""
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer: BaseSerializer) -> None:
        """Save the appointment and notify the doctor in the background."""
        appointment = serializer.save()
        transaction.on_commit(
            lambda: notify_doctor_new_appointment.delay(appointment.pk)
        )

    def _change_status(self, transition: str) -> Response:
        """Apply a status transition if it is allowed from the current one."""
        appointment = self.get_object()

        if appointment.status not in ALLOWED_TRANSITIONS[transition]:
            raise ValidationError(
                _(
                    "This action is not allowed for an appointment "
                    "with status '%(status)s'."
                )
                % {"status": status_label(appointment.status)}
            )

        getattr(appointment, transition)()
        transaction.on_commit(
            lambda: send_appointment_status_email.delay(appointment.pk)
        )
        return Response(AppointmentSerializer(appointment).data)

    @action(methods=("POST",), detail=True, url_path="confirm", url_name="confirm")
    @rate_limit(scope="user", requests=30, period="minute")
    def confirm(self, request: Request, pk: str | None = None) -> Response:
        """Doctor confirms a pending appointment."""
        return self._change_status("confirm")

    @action(methods=("POST",), detail=True, url_path="complete", url_name="complete")
    @rate_limit(scope="user", requests=30, period="minute")
    def complete(self, request: Request, pk: str | None = None) -> Response:
        """Doctor marks a confirmed appointment as completed."""
        return self._change_status("complete")

    @action(methods=("POST",), detail=True, url_path="cancel", url_name="cancel")
    @rate_limit(scope="user", requests=30, period="minute")
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        """Patient or doctor cancels an active appointment."""
        return self._change_status("cancel")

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
