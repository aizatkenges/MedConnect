
"""Custom permissions for the reviews API."""

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.users.models import User

from .models import Review


class IsReviewOwnerOrAdminOrReadOnly(BasePermission):
    """Allow reading reviews and restrict write access."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Check whether the user can access the reviews endpoint."""
        if request.method in SAFE_METHODS:
            return True

        return request.user.is_authenticated

    def has_object_permission(
        self, request: Request, view: APIView, obj: Review
    ) -> bool:
        """Check whether the user can modify a particular review."""
        if request.method in SAFE_METHODS:
            return True

        user = request.user

        return (
            user.role == User.Role.ADMIN
            or obj.appointment.patient_id == user.pk
        )
