"""URLs of the users app."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from apps.users.tokens import UserTokenRefreshView
from apps.users.views import UserViewSet

router = SimpleRouter(trailing_slash=False)
router.register(prefix="", viewset=UserViewSet, basename="user")

urlpatterns = [
    path(
        "token/refresh",
        UserTokenRefreshView.as_view(),
        name="token_refresh",
    ),
    *router.urls,
]
