from typing import Any

from django.utils.translation import gettext_lazy

from rest_framework.permissions import BasePermission
from rest_framework.request import Request as DRFRequest

from apps.users.models import Role, User


class IsUserOwner(BasePermission):

    message = gettext_lazy("Permission denied! You don't own this account.")

    def has_object_permission(self, request: DRFRequest, view: Any, obj: User) -> bool:
        user: Any = request.user
        return bool(user and user.is_authenticated and obj.pk == user.pk)


class IsDoctorRole(BasePermission):

    message = gettext_lazy("Only doctors can do this.")

    def has_permission(self, request: DRFRequest, view: Any) -> bool:
        user: Any = request.user
        return bool(user and user.is_authenticated and user.role == Role.DOCTOR)


class IsPatientRole(BasePermission):

    message = gettext_lazy("Only patients can do this.")

    def has_permission(self, request: DRFRequest, view: Any) -> bool:
        user: Any = request.user
        return bool(user and user.is_authenticated and user.role == Role.PATIENT)
