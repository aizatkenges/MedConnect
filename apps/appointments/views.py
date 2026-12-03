from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.serializers import BaseSerializer
from rest_framework.viewsets import ModelViewSet


from django.db.models import QuerySet

from .models import Appointment
from .serializers import AppointmentCreateSerializer, AppointmentSerializer

class AppointmentViewSet(ModelViewSet):
    """Provides CRUD operations for appointments."""

    queryset = Appointment.objects.select_related(
        "patient",
        "doctor__user",
        "doctor__specialization",
    )

    permission_classes = (IsAuthenticated,)  # replaced in Task 3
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
    