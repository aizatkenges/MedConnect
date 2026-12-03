from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.viewsets import ModelViewSet
from .decorators import rate_limit

from django.db import transaction

from .models import Medication, MedicationCategory, Prescription
from .serializers import (
    MedicationCategorySerializer,
    MedicationSerializer,
    PrescriptionSerializer,
)

from .permissions import (
    MedicationCategoryPermission,
    MedicationPermission,
    PrescriptionPermission,
)

from .caches import ActiveMedicationCategoriesCacheAccessor

from .tasks import (
    send_medication_added_email,
    send_prescription_created_email,
)

class PrescriptionViewSet(ModelViewSet):
    """Provides CRUD operations for prescriptions"""
    queryset = Prescription.objects.all()
    serializer_class = PrescriptionSerializer
    permission_classes = (PrescriptionPermission,)

    @action(
        methods=('GET',),
        detail=True,
        url_path="medications",
        url_name="medications",
    )
    @rate_limit(
        scope="user",
        requests=20,
        period="minute",
    )

    def medications(
        self,
        request: DRFRequest,
        pk: str | None = None,
    ) -> DRFResponse:
        """Return all medications belonging to one prescription"""

        prescription = self.get_object()
        medications = prescription.medications.objects.all()

        serializer = MedicationSerializer(
            medications,
            many=True,
        )

        return DRFResponse(data=serializer.data)

    def get_queryset(self):
        """Return prescriptions visible to the current user"""
        queryset = super().get_queryset()
        user = self.request.user

        if not user.is_authenticated:
            return queryset.none()

        if user.role == "admin":
            return queryset

        if user.role == "doctor":
            return queryset.filter(
                appointment__doctor__user__id=user.id,
            )

        if user.role == "patient":
            return queryset.filter(
                appointment__patient_id=user.id,
            )

        return queryset.none()

    def perform_create(self, serializer) -> None:
        """Create a prescription and start its email task."""

        prescription = serializer.save()

        transaction.on_commit(
            lambda prescription_id = prescription.id: (
                send_prescription_created_email.delay(
                    prescription_id
                )
            )
        )

class MedicationCategoryViewSet(ModelViewSet):
    """Provides CRUD operations for medication categories"""

    queryset = MedicationCategory.objects.all()
    serializer_class = MedicationCategorySerializer
    permission_classes = (MedicationCategoryPermission,)

    @action(
        methods=('GET',),
        detail=False,
        url_path="active",
        url_name="active",
    )
    @rate_limit(
        scope="user_or_ip",
        requests=5,
        period="second",
    )
    def active_categories(
        self,
        request: DRFRequest,
    )-> DRFResponse:
        """Return categories available for new medications"""

        categories_data = (
            ActiveMedicationCategoriesCacheAccessor.get()
        )

        return DRFResponse(data=categories_data)

    def perform_create(self, serializer) -> None:
        """Create a category and clear the old cache"""

        serializer.save()
        ActiveMedicationCategoriesCacheAccessor.delete()

    def perform_update(self, serializer) -> None:
        """Update a category and clear the old cache"""
        serializer.save()
        ActiveMedicationCategoriesCacheAccessor.delete()


    def perform_destroy(self, instance) -> None:
        """Delete a category and clear the old cache"""

        instance.delete()
        ActiveMedicationCategoriesCacheAccessor.delete()
    

class MedicationViewSet(ModelViewSet):
    """Provides CRUD operations for medications"""
    queryset = Medication.objects.all()
    serializer_class = MedicationSerializer
    permission_classes = (MedicationPermission,)


    def get_queryset(self):
        """Return medications visible to the current user"""

        self.queryset = super().get_queryset()
        user = self.request.user

        if not user.is_authenticated:
                return queryset.none()
        
        if user.role == "admin":
            return queryset
        
        if user.role == "doctor":
            return queryset.filter(
            prescription__appointment__doctor__user__id=user.id,
            )
        
        if user.role == "patient":
            return queryset.filter(
            prescription__appointment__patient_id=user.id,
            )
        
        return queryset.none()

    def perform_create(self, serializer) -> None:
        """Create a medication and start its email task. """

        medication = serializer.save()

        transaction.on_commit(
            lambda medication_id=medication.id:(
                send_medication_added_email.delay(
                    medication_id
                )
            )
        )



