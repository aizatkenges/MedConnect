from django.utils.translation import gettext_lazy as _
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.users.models import Role

from .models import Medication, MedicationCategory, Prescription


class PrescriptionPermission(BasePermission):
    """Controls access to prescription objects."""

    message = _("You do not have permission to access this prescription")

    def has_permission(
        self,
        request: Request,
        view: APIView,
    ) -> bool:
        """Check the access to the whole endpoint."""
        user = request.user

        if not user.is_authenticated:
            return False
        # Patients and doctors can read prescription data
        if request.method in SAFE_METHODS:
            return True

        # Only doctors and admins can create, update or delete
        return user.role in (Role.DOCTOR, Role.ADMIN)

    def has_object_permission(
        self,
        request: Request,
        view: APIView,
        obj: Prescription,
    ) -> bool:
        """Check the access to one object."""
        user = request.user

        if user.role == Role.ADMIN:
            return True

        appointment = obj.appointment

        # A patient can read a prescription
        if request.method in SAFE_METHODS:
            return (
                appointment.patient_id == user.id
                or appointment.doctor.user_id == user.id
            )
        # Only the doctor assigned to the appointment can change it
        return appointment.doctor.user_id == user.id


class MedicationPermission(BasePermission):
    """Controls access to medication objects."""

    message = _("You do not have permission to access this medication")

    def has_permission(
        self,
        request: Request,
        view: APIView,
    ) -> bool:
        """Check the access to the whole endpoint."""
        user = request.user

        if not user.is_authenticated:
            return False

        if request.method in SAFE_METHODS:
            return True

        return user.role in (Role.DOCTOR, Role.ADMIN)

    def has_object_permission(
        self,
        request: Request,
        view: APIView,
        obj: Medication,
    ) -> bool:
        """Check the access to one object."""
        user = request.user

        if user.role == Role.ADMIN:
            return True

        appointment = obj.prescription.appointment

        if request.method in SAFE_METHODS:
            return (
                appointment.patient_id == user.id
                or appointment.doctor.user_id == user.id
            )

        return appointment.doctor.user_id == user.id


class MedicationCategoryPermission(BasePermission):
    """Allows everyone authenticated to read categories."""

    message = _("Only an admin can manage medication categories")

    def has_permission(
        self,
        request: Request,
        view: APIView,
    ) -> bool:
        """Check the access to the whole endpoint."""
        user = request.user

        if not user.is_authenticated:
            return False

        if request.method in SAFE_METHODS:
            return True

        return user.role == Role.ADMIN

    def has_object_permission(
        self, request: Request, view: APIView, obj: MedicationCategory
    ) -> bool:
        """Check the access to one object."""
        if request.method in SAFE_METHODS:
            return True

        return request.user.role == Role.ADMIN
