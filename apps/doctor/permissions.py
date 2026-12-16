"""Custom permissions of the doctor app."""

from typing import Any

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.users.models import Role

from .models import DoctorProfile, DoctorSchedule


def is_admin(user: Any) -> bool:
    """Return True for staff users and users with the admin role."""
    return bool(
        user
        and user.is_authenticated
        and (user.is_staff or getattr(user, "role", None) == Role.ADMIN)
    )


def is_doctor(user: Any) -> bool:
    """Return True for logged-in users with the doctor role."""
    return bool(
        user
        and user.is_authenticated
        and getattr(user, "role", None) == Role.DOCTOR
    )


class SpecializationPermission(BasePermission):
    """Everyone can read specializations, only admins change them."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow reading for everyone and writing for admins."""
        if request.method in SAFE_METHODS:
            return True
        return is_admin(request.user)

    def has_object_permission(
        self, request: Request, view: APIView, obj: Any
    ) -> bool:
        """Apply the same rule to one specialization."""
        if request.method in SAFE_METHODS:
            return True
        return is_admin(request.user)


class DoctorProfilePermission(BasePermission):
    """Everyone can find doctors.

    Only admins create or delete profiles; a doctor can change only
    their own profile.
    """

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Check access to the whole endpoint."""
        if request.method in SAFE_METHODS:
            return True
        if getattr(view, "action", None) in ("create", "destroy"):
            return is_admin(request.user)
        return is_admin(request.user) or is_doctor(request.user)

    def has_object_permission(
        self, request: Request, view: APIView, obj: DoctorProfile
    ) -> bool:
        """Check access to one doctor profile."""
        if request.method in SAFE_METHODS:
            return True
        if is_admin(request.user):
            return True
        return obj.user_id == request.user.id


class DoctorSchedulePermission(BasePermission):
    """Everyone can see working hours.

    A doctor manages only their own hours; an admin manages all.
    """

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow writing only for doctors and admins."""
        if request.method in SAFE_METHODS:
            return True
        return is_admin(request.user) or is_doctor(request.user)

    def has_object_permission(
        self, request: Request, view: APIView, obj: DoctorSchedule
    ) -> bool:
        """Only the owner doctor or an admin changes the hours."""
        if request.method in SAFE_METHODS:
            return True
        if is_admin(request.user):
            return True
        return obj.doctor.user_id == request.user.id
