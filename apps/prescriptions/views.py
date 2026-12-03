from django.db.models import QuerySet
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.viewsets import ModelViewSet

from .caches import ActiveMedicationCategoriesCacheAccessor
from .decorators import rate_limit
from .models import Medication, MedicationCategory, Prescription
from .permissions import (
    MedicationCategoryPermission,
    MedicationPermission,
    PrescriptionPermission,
)
from .serializers import (
    MedicationCategorySerializer,
    MedicationSerializer,
    PrescriptionSerializer,
)
from .services import (
    MedicationCategoryService,
    MedicationService,
    PrescriptionService,
)


class PrescriptionViewSet(ModelViewSet):
    """Provides CRUD operations for prescriptions."""

    queryset = Prescription.objects.all()
    serializer_class = PrescriptionSerializer
    permission_classes = (PrescriptionPermission,)

    @action(
        methods=("GET",),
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
        """Return all medications belonging to one prescription."""
        prescription = self.get_object()
        medications = prescription.medications.all()
        serializer = MedicationSerializer(
            medications,
            many=True,
        )

        return DRFResponse(data=serializer.data)

    def get_queryset(self) -> QuerySet[Prescription]:
        """Return prescriptions visible to the current user."""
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

    def perform_create(self, serializer: PrescriptionSerializer) -> None:
        """Create a prescription through the business layer."""
        PrescriptionService.create(serializer)


class MedicationCategoryViewSet(ModelViewSet):
    """Provides CRUD operations for medication categories."""

    queryset = MedicationCategory.objects.all()
    serializer_class = MedicationCategorySerializer
    permission_classes = (MedicationCategoryPermission,)

    @action(
        methods=("GET",),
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
    ) -> DRFResponse:
        """Return categories available for new medications."""
        categories_data = ActiveMedicationCategoriesCacheAccessor.get()

        return DRFResponse(data=categories_data)

    def perform_create(self, serializer: MedicationCategorySerializer) -> None:
        """Create a category through the business layer."""
        MedicationCategoryService.create(serializer)

    def perform_update(self, serializer: MedicationCategorySerializer) -> None:
        """Update a category through the business layer."""
        MedicationCategoryService.update(serializer)

    def perform_destroy(self, instance: MedicationCategory) -> None:
        """Delete a category through the business layer."""
        MedicationCategoryService.delete(instance)


class MedicationViewSet(ModelViewSet):
    """Provides CRUD operations for medications."""

    queryset = Medication.objects.all()
    serializer_class = MedicationSerializer
    permission_classes = (MedicationPermission,)

    def get_queryset(self) -> QuerySet[Medication]:
        """Return medications visible to the current user."""
        queryset = super().get_queryset()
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

    def perform_create(self, serializer: MedicationSerializer) -> None:
        """Create a medication through the business layer."""
        MedicationService.add(serializer)
