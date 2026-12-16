"""API views of the doctor app."""

from typing import Any

from django.db.models import Avg, Count, Q, QuerySet
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.status import HTTP_200_OK, HTTP_201_CREATED
from rest_framework.viewsets import ModelViewSet

from apps.appointments.models import Appointment
from apps.common.pagination import StandardResultsSetPagination
from apps.users.decorators import rate_limit

from .caches import SpecializationListCache
from .models import (
    DoctorProfile,
    DoctorSchedule,
    Specialization,
    weekday_order,
)
from .permissions import (
    DoctorProfilePermission,
    DoctorSchedulePermission,
    SpecializationPermission,
    is_doctor,
)
from .serializers import (
    DoctorProfileReadSerializer,
    DoctorProfileWriteSerializer,
    DoctorScheduleReadSerializer,
    DoctorScheduleWriteSerializer,
    SpecializationReadSerializer,
    SpecializationWriteSerializer,
)
from .services import ScheduleService

READ_ACTIONS = ("list", "retrieve", "me", "schedule")


class ReadWriteSerializerMixin:
    """Use read_serializer_class for reading and serializer_class else."""

    read_serializer_class: type[BaseSerializer]

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Return the read serializer for the read actions."""
        if getattr(self, "action", None) in READ_ACTIONS:
            return self.read_serializer_class
        return super().get_serializer_class()  # type: ignore[misc]

    def _read_response(self, instance: Any, status_code: int) -> Response:
        """Answer a write request with the object in the read format."""
        serializer = self.read_serializer_class(
            instance,
            context=self.get_serializer_context(),  # type: ignore[attr-defined]
        )
        return Response(serializer.data, status=status_code)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Create the object and return it in the read format."""
        serializer = self.get_serializer(data=request.data)  # type: ignore
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)  # type: ignore[attr-defined]
        return self._read_response(serializer.instance, HTTP_201_CREATED)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Update the object and return it in the read format."""
        partial = kwargs.pop("partial", False)
        instance = self.get_object()  # type: ignore[attr-defined]
        serializer = self.get_serializer(  # type: ignore[attr-defined]
            instance, data=request.data, partial=partial
        )
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)  # type: ignore[attr-defined]
        return self._read_response(serializer.instance, HTTP_200_OK)


class SpecializationViewSet(ReadWriteSerializerMixin, ModelViewSet):
    """CRUD for specializations; the list is cached in Redis."""

    queryset = Specialization.objects.all()
    serializer_class = SpecializationWriteSerializer
    read_serializer_class = SpecializationReadSerializer
    permission_classes = (SpecializationPermission,)
    pagination_class = StandardResultsSetPagination
    search_fields = ("name",)
    ordering_fields = ("name",)

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Return the cached list; with ?search the database is used."""
        if request.query_params.get("search"):
            return super().list(request, *args, **kwargs)
        data = SpecializationListCache.get()
        page = self.paginate_queryset(data)
        return self.get_paginated_response(page)

    @rate_limit(scope="user", requests=10, period="minute")
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Create a specialization, 10 requests a minute per admin."""
        return super().create(request, *args, **kwargs)


class DoctorProfileViewSet(ReadWriteSerializerMixin, ModelViewSet):
    """CRUD for doctor profiles plus "me" and "schedule" actions."""

    queryset = DoctorProfile.objects.all()
    serializer_class = DoctorProfileWriteSerializer
    read_serializer_class = DoctorProfileReadSerializer
    permission_classes = (DoctorProfilePermission,)
    pagination_class = StandardResultsSetPagination
    filterset_fields = {
        "specialization": ["exact"],
        "consultation_price": ["gte", "lte"],
        "experience_years": ["gte"],
    }
    search_fields = (
        "user__first_name",
        "user__last_name",
        "specialization__name",
    )
    ordering_fields = (
        "consultation_price",
        "experience_years",
        "average_rating",
    )

    def get_queryset(self) -> QuerySet[DoctorProfile]:
        """Load user and specialization and count rating and visits."""
        queryset = (
            super()
            .get_queryset()
            .select_related("user", "specialization")
            .order_by("user__last_name", "user__first_name", "pk")
        )
        if self.action in READ_ACTIONS:
            queryset = queryset.annotate(
                average_rating=Avg("appointments__reviews__rating"),
                completed_visits=Count(
                    "appointments",
                    filter=Q(
                        appointments__status=Appointment.Status.COMPLETED
                    ),
                    distinct=True,
                ),
            )
        return queryset

    @rate_limit(scope="user", requests=10, period="minute")
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Create a profile, 10 requests a minute per admin."""
        return super().create(request, *args, **kwargs)

    @rate_limit(scope="user", requests=20, period="minute")
    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Change a profile, 20 requests a minute per user."""
        return super().update(request, *args, **kwargs)

    @action(methods=("GET",), detail=False, url_path="me")
    def me(self, request: Request) -> Response:
        """Return the profile of the logged-in doctor."""
        if not is_doctor(request.user):
            raise NotFound(_("You do not have a doctor profile."))
        doctor = get_object_or_404(self.get_queryset(), user=request.user)
        return Response(self.get_serializer(doctor).data)

    @action(methods=("GET",), detail=True, url_path="schedule")
    def schedule(self, request: Request, pk: str | None = None) -> Response:
        """Return the working week of one doctor, Monday first."""
        doctor = self.get_object()
        schedules = (
            DoctorSchedule.objects.filter(doctor=doctor)
            .select_related("doctor__user")
            .order_by(weekday_order(), "start_time")
        )
        serializer = DoctorScheduleReadSerializer(schedules, many=True)
        return Response(serializer.data)


class DoctorScheduleViewSet(ReadWriteSerializerMixin, ModelViewSet):
    """CRUD for working hours; the doctor gets an e-mail on changes."""

    queryset = DoctorSchedule.objects.select_related("doctor__user")
    serializer_class = DoctorScheduleWriteSerializer
    read_serializer_class = DoctorScheduleReadSerializer
    permission_classes = (DoctorSchedulePermission,)
    pagination_class = StandardResultsSetPagination
    filterset_fields = ("doctor", "day_of_week")
    ordering_fields = ("start_time",)

    def get_queryset(self) -> QuerySet[DoctorSchedule]:
        """Sort the hours Monday first."""
        return super().get_queryset().order_by(
            "doctor", weekday_order(), "start_time"
        )

    @rate_limit(scope="user", requests=20, period="minute")
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Add working hours, 20 requests a minute per user."""
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer: BaseSerializer) -> None:
        """Save through the business layer."""
        ScheduleService.save(serializer)

    def perform_update(self, serializer: BaseSerializer) -> None:
        """Save through the business layer."""
        ScheduleService.save(serializer)

    def perform_destroy(self, instance: DoctorSchedule) -> None:
        """Delete through the business layer."""
        ScheduleService.delete(instance)
