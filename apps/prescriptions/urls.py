from rest_framework.routers import SimpleRouter

from .views import (
    MedicationCategoryViewSet,
    MedicationViewSet,
    PrescriptionViewSet,
)

router = SimpleRouter(trailing_slash=False)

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

urlpatterns = router.urls
