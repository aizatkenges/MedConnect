from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from .models import Appointment

DOCTOR_ACTIONS = ("confirm", "complete")
SHARED_ACTIONS = ("cancel",)


def _is_admin(user) -> bool:
    return user.is_staff or getattr(user, "role", None) == "admin"


class AppointmentPermission(BasePermission):
    """Role-based access rules for appointments."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        """View-level check: who may call which action at all."""
        user = request.user

        if not user.is_authenticated:
            return False
        if _is_admin(user):
            return True

        role = getattr(user, "role", None)
        action = getattr(view, "action", None)

        if action in ("list", "retrieve", "available_slots"):
            return role in ("patient", "doctor")
        if action in ("create", "update", "partial_update"):
            return role == "patient"
        if action in DOCTOR_ACTIONS:
            return role == "doctor"
        if action in SHARED_ACTIONS:
            return role in ("patient", "doctor")
        # destroy and any unknown action: admin only
        return False

    def has_object_permission(
        self,
        request: Request,
        view: APIView,
        obj: Appointment,
    ) -> bool:
        """Object-level check: is this appointment the user's own."""
        user = request.user

        if _is_admin(user):
            return True

        role = getattr(user, "role", None)
        action = getattr(view, "action", None)

        if role == "patient":
            if obj.patient_id != user.id:
                return False
            if request.method in SAFE_METHODS or action in SHARED_ACTIONS:
                return True
            # a patient can edit only a pending appointment
            return obj.status == Appointment.Status.PENDING

        if role == "doctor":
            return obj.doctor.user_id == user.id and (
                request.method in SAFE_METHODS
                or action in DOCTOR_ACTIONS + SHARED_ACTIONS
            )

        return False
