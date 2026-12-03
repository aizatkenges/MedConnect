from typing import Any

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView
from django.utils.translation import gettext_lazy as _

from .models import Medication, MedicationCategory, Prescription

class PrescriptionPermission(BasePermission):
    """Controls access to prescription objects"""

    message = _("You do not have permission to access this prescription")

    def has_permission(
            self,
            request: Request,
            view: APIView,
    )-> bool:
        user = request.user

        if not user.is_authenticated:
            return False
        # Patients and doctors can read prescription data
        if request.method in SAFE_METHODS:
            return True

        # Only doctors and admins can create, update or delete
        return user.role in ("doctor", "admin")

    def has_object_permission(
            self, 
            request: Request, 
            view : APIView,
            obj: Prescription,
    ) -> bool:
        user = request.user

        if user.role == "admin":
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
    """Controls access to medication objects"""

    message = _("You do not have permission to access this medication")

    def has_permission(
        self, 
        request: Request, 
        view : APIView,
    ) -> bool:
        user = request.user

        if not user.is_authenticated:
            return False

        if request.method in SAFE_METHODS:
            return True

        return user.role in ("doctor", "admin")

    def has_object_permission(
            self, 
            request: Request, 
            view : APIView,
            obj: Medication,
        ) -> bool:
            user = request.user

            if user.role == "admin":
                    return True
            
            appointment = obj.prescription.appointment
            
                 
            if request.method in SAFE_METHODS:
                return (
                    appointment.patient_id == user.id
                    or appointment.doctor.user_id == user.id
                )
             
            return appointment.doctor.user_id == user.id
            



class MedicationCategoryPermission(BasePermission):
    """Allows everyone authenticated to read categories"""

    message = _("Only an admin can manage medication categories")

    def has_permission(
        self, 
        request: Request, 
        view : APIView,
        ) -> bool:
        user = request.user
    
        if not user.is_authenticated:
            return False
    
        if request.method in SAFE_METHODS:
            return True
    
        return user.role == "admin"

    def has_object_permission(
        self, 
        request: Request, 
        view : APIView,
        obj: MedicationCategory
    ) -> bool:
        if request.method in SAFE_METHODS:
            return True
     
        return request.user.role == "admin"
     
     