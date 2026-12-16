"""Mixins which remove repeated code from the prescriptions views."""

from typing import Any

from django.db.models import QuerySet
from rest_framework.serializers import BaseSerializer

from apps.users.models import Role

READ_ACTIONS = ("list", "retrieve")


class ReadWriteSerializerMixin:
    """Use one serializer for reading and another one for writing.

    The view sets serializer_class (write) and read_serializer_class.
    """

    read_serializer_class: type[BaseSerializer]

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Return the read serializer for list and retrieve."""
        if getattr(self, "action", None) in READ_ACTIONS:
            return self.read_serializer_class
        return super().get_serializer_class()  # type: ignore[misc]


class RoleQuerysetMixin:
    """Show to every user only the rows of their own appointments.

    The view sets the lookups from its model to the doctor user and to
    the patient, for example "appointment__doctor__user_id".
    """

    doctor_lookup: str
    patient_lookup: str

    def get_queryset(self) -> QuerySet[Any]:
        """Filter the rows by the role of the current user."""
        queryset = super().get_queryset()  # type: ignore[misc]
        user = self.request.user  # type: ignore[attr-defined]

        if not user.is_authenticated:
            return queryset.none()
        if user.role == Role.ADMIN:
            return queryset
        if user.role == Role.DOCTOR:
            return queryset.filter(**{self.doctor_lookup: user.id})
        if user.role == Role.PATIENT:
            return queryset.filter(**{self.patient_lookup: user.id})
        return queryset.none()
