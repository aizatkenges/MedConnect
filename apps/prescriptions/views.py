from django.db.models import Count, Prefetch, QuerySet
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.viewsets import ModelViewSet

from apps.common.pagination import StandardResultsSetPagination

from .caches import ActiveMedicationCategoriesCacheAccessor
from .decorators import rate_limit
from .mixins import READ_ACTIONS, ReadWriteSerializerMixin, RoleQuerysetMixin
from .models import Medication, MedicationCategory, Prescription
from .permissions import (
    MedicationCategoryPermission,
    MedicationPermission,
    PrescriptionPermission,
)
from .serializers import (
    MedicationCategoryReadSerializer,
    MedicationCategorySerializer,
    MedicationReadSerializer,
    MedicationSerializer,
    PrescriptionReadSerializer,
    PrescriptionSerializer,
)
from .services import (
    MedicationCategoryService,
    MedicationService,
    PrescriptionService,
)


class PrescriptionViewSet(
    RoleQuerysetMixin,
    ReadWriteSerializerMixin,
    ModelViewSet,
):
    """Provides CRUD operations for prescriptions."""

    queryset = Prescription.objects.select_related(
        "appointment__doctor",
    ).order_by("-created_at", "pk")

    serializer_class = PrescriptionSerializer
    read_serializer_class = PrescriptionReadSerializer
    permission_classes = (PrescriptionPermission,)
    filterset_fields = ("appointment",)
    pagination_class = StandardResultsSetPagination
    doctor_lookup = "appointment__doctor__user_id"
    patient_lookup = "appointment__patient_id"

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
        medications = prescription.medications.select_related("category")
        serializer = MedicationReadSerializer(
            medications,
            many=True,
        )

        return DRFResponse(data=serializer.data)

    def get_queryset(self) -> QuerySet[Prescription]:
        """Add the medications and their count for read requests."""
        queryset = super().get_queryset()

        if self.action in READ_ACTIONS:
            queryset = queryset.annotate(
                medications_count=Count("medications"),
            ).prefetch_related(
                Prefetch(
                    "medications",
                    queryset=Medication.objects.select_related("category"),
                ),
            )
        return queryset

    def perform_create(self, serializer: PrescriptionSerializer) -> None:
        """Create a prescription through the business layer."""
        PrescriptionService.create(serializer)


class MedicationCategoryViewSet(ReadWriteSerializerMixin, ModelViewSet):
    """Provides CRUD operations for medication categories."""

    queryset = MedicationCategory.objects.all()
    serializer_class = MedicationCategorySerializer
    read_serializer_class = MedicationCategoryReadSerializer
    permission_classes = (MedicationCategoryPermission,)
    filterset_fields = ("is_active",)
    pagination_class = StandardResultsSetPagination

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


class MedicationViewSet(
    RoleQuerysetMixin,
    ReadWriteSerializerMixin,
    ModelViewSet,
):
    """Provides CRUD operations for medications."""

    queryset = Medication.objects.select_related(
        "prescription__appointment__doctor",
        "category",
    ).order_by("name", "pk")

    serializer_class = MedicationSerializer
    read_serializer_class = MedicationReadSerializer
    permission_classes = (MedicationPermission,)
    filterset_fields = ("category",)
    pagination_class = StandardResultsSetPagination
    doctor_lookup = "prescription__appointment__doctor__user_id"
    patient_lookup = "prescription__appointment__patient_id"

    def perform_create(self, serializer: MedicationSerializer) -> None:
        """Create a medication through the business layer."""
        MedicationService.add(serializer)
