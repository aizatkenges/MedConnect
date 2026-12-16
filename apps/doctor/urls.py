"""URLs of the doctor app (mounted at /api/v1/)."""

from rest_framework.routers import SimpleRouter

from .views import (
    DoctorProfileViewSet,
    DoctorScheduleViewSet,
    SpecializationViewSet,
)

router = SimpleRouter(trailing_slash=False)
router.register(
    prefix="specializations",
    viewset=SpecializationViewSet,
    basename="specialization",
)
router.register(
    prefix="doctors",
    viewset=DoctorProfileViewSet,
    basename="doctor",
)
router.register(
    prefix="schedules",
    viewset=DoctorScheduleViewSet,
    basename="schedule",
)

urlpatterns = router.urls
