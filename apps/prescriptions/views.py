from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.viewsets import ModelViewSet

from .models import Medication, MedicationCategory, Prescription
from .serializers import (
    MedicationCategorySerializer,
    MedicationSerializer,
    PrescriptionSerializer,
)

class PrescriptionViewSet(ModelViewSet):
    """Provides CRUD operations for prescriptions"""
    queryset = Prescription.objects.all()
    serializer_class = PrescriptionSerializer

    @action(
        methods=('GET',),
        detail=True,
        url_path="medications",
        url_name="medications",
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

class MedicationCategoryViewSet(ModelViewSet):
    """Provides CRUD operations for medication categories"""

    queryset = MedicationCategory.objects.all()
    serializer_class = MedicationCategorySerializer

    @action(
        methods=('GET',),
        detail=False,
        url_path="active",
        url_name="active",
    )

    def active_categories(
        self,
        request: DRFRequest,
    )-> DRFResponse:
        """Return categories that can be used for new medications"""
        
        categories = self.get_queryset().filter(is_active=True)
        serializer = self.get_serializer(
            categories,
            many=True,
        )

        return DRFResponse(data=serializer.data)

class MedicationViewSet(ModelViewSet):
    """Provides CRUD operations for medications"""
    queryset = Medication.objects.all()
    serializer_class = MedicationSerializer

    


