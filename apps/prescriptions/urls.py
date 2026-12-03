from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    MedicationCategoryViewSet,
    MedicationViewSet,
    PrescriptionViewSet,
)

router = DefaultRouter(trailing_slash=False)

router.register(
    prefix="prescriptions",
    viewset=PrescriptionViewSet,
    basename="prescription",
)

router.register(
    prefix="medications",
    viewset=MedicationViewSet,
    basename="medication",
)

router.register(
    prefix="categories",
    viewset=MedicationCategoryViewSet,
    basename="medication-category",
)


urlpatterns = [
    path("v1/", include(router.urls)),
]
