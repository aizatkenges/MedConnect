"""URLs of the reviews app (mounted at /api/v1/)."""

from rest_framework.routers import SimpleRouter

from .views import ReviewViewSet

router = SimpleRouter(trailing_slash=False)
router.register(prefix="reviews", viewset=ReviewViewSet, basename="review")

urlpatterns = router.urls
