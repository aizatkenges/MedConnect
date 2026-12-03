"""Custom permissions of the users app."""

from typing import Any

from django.utils.translation import gettext_lazy
from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from apps.users.models import Role, User


def has_role(request: Request, role: str) -> bool:
    """Return True if the request user is authenticated and has the role."""
    user: Any = request.user
    return bool(user and user.is_authenticated and user.role == role)


class IsUserOwner(BasePermission):
    """Allow a user to work only with his own account."""

    message = gettext_lazy("Permission denied! You don't own this account.")

    def has_permission(self, request: Request, view: Any) -> bool:
        """Allow only authenticated users to reach the view."""
        user: Any = request.user
        return bool(user and user.is_authenticated)

    def has_object_permission(
        self, request: Request, view: Any, obj: User
    ) -> bool:
        """Allow the action only if the account belongs to the user."""
        user: Any = request.user
        return bool(user and user.is_authenticated and obj.pk == user.pk)


class IsAdminRole(BasePermission):
    """Allow the action only to the users with the admin role."""

    message = gettext_lazy("Only admins can do this.")

    def has_permission(self, request: Request, view: Any) -> bool:
        """Check the role of the user."""
        return has_role(request, Role.ADMIN)


class IsDoctorRole(BasePermission):
    """Allow the action only to the users with the doctor role."""

    message = gettext_lazy("Only doctors can do this.")

    def has_permission(self, request: Request, view: Any) -> bool:
        """Check the role of the user."""
        return has_role(request, Role.DOCTOR)


class IsPatientRole(BasePermission):
    """Allow the action only to the users with the patient role."""

    message = gettext_lazy("Only patients can do this.")

    def has_permission(self, request: Request, view: Any) -> bool:
        """Check the role of the user."""
        return has_role(request, Role.PATIENT)
