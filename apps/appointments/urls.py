from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AppointmentViewSet

router = DefaultRouter(trailing_slash=False)
router.register(
    prefix="appointments",
    viewset=AppointmentViewSet,
    basename="appointment",
)

urlpatterns = [
    path("v1/", include(router.urls)),
]
