"""URLs of the appointments app (mounted at /api/v1/)."""

from rest_framework.routers import SimpleRouter

from .views import AppointmentViewSet

router = SimpleRouter(trailing_slash=False)
router.register(
    prefix="appointments",
    viewset=AppointmentViewSet,
    basename="appointment",
)

urlpatterns = router.urls
