"""Views of the users app."""

from typing import Any

from django.utils.translation import gettext
from rest_framework.decorators import action
from rest_framework.mixins import ListModelMixin, RetrieveModelMixin
from rest_framework.permissions import (
    AllowAny,
    BasePermission,
    IsAuthenticated,
)
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.status import HTTP_200_OK, HTTP_201_CREATED
from rest_framework.viewsets import GenericViewSet

from apps.users.decorators import rate_limit
from apps.users.models import User
from apps.users.permissions import IsAdminRole, IsUserOwner
from apps.users.serializers import (
    UserLoginSerializer,
    UserRegisterSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from apps.users.services import UserService
from apps.users.tokens import (
    ACCESS_TOKEN_HEADER,
    REFRESH_TOKEN_HEADER,
    UserRefreshToken,
)


class UserViewSet(ListModelMixin, RetrieveModelMixin, GenericViewSet):
    """Registration, login and CRUD of the user accounts.

    Create is the register action, read is the retrieve, me and list
    (only for admins) actions, update and delete work with own account.
    """

    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = (IsAuthenticated, IsUserOwner)
    filterset_fields = ("role", "preferred_language")
    http_method_names = (
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
    )

    def get_permissions(self) -> list[BasePermission]:
        """Return the list of permissions, only admins can list users."""
        if self.action == "list":
            return [IsAuthenticated(), IsAdminRole()]
        return super().get_permissions()

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Return the serializer for the current action."""
        if self.action == "register":
            return UserRegisterSerializer
        if self.action == "login":
            return UserLoginSerializer
        if self.action in ("update", "partial_update"):
            return UserUpdateSerializer
        return UserSerializer

    @action(
        methods=("POST",),
        detail=False,
        url_path="register",
        permission_classes=(AllowAny,),
    )
    @rate_limit(scope="ip", requests=3, period="minute")
    def register(
        self, request: Request, *args: Any, **kwargs: Any
    ) -> Response:
        """Create a new account (3 requests per minute from one IP)."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user: User = serializer.save()
        return Response(UserSerializer(user).data, status=HTTP_201_CREATED)

    @action(
        methods=("POST",),
        detail=False,
        url_path="login",
        permission_classes=(AllowAny,),
    )
    @rate_limit(scope="ip", requests=5, period="minute")
    def login(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Return JWT tokens (5 requests per minute from one IP)."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user: User = serializer.validated_data["user"]

        refresh: UserRefreshToken = UserRefreshToken.for_user(user)
        access: str = str(refresh.access_token)

        # The tokens go in the headers X-Access-Token and X-Refresh-Token
        # and also in the body, so old clients keep working.
        return Response(
            data={
                "id": user.pk,
                "email": user.email,
                "role": user.role,
                "access": access,
                "refresh": str(refresh),
            },
            status=HTTP_200_OK,
            headers={
                ACCESS_TOKEN_HEADER: access,
                REFRESH_TOKEN_HEADER: str(refresh),
            },
        )

    @action(
        methods=("GET",),
        detail=False,
        url_path="me",
        permission_classes=(IsAuthenticated,),
    )
    def me(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Return the account of the current user."""
        return Response(UserSerializer(request.user).data)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Update the profile of the account."""
        user: User = self.get_object()
        serializer = self.get_serializer(
            user, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        updated: User = serializer.save()
        return Response(UserSerializer(updated).data)

    def partial_update(
        self, request: Request, *args: Any, **kwargs: Any
    ) -> Response:
        """Update only the sent fields of the profile."""
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Delete the account (soft delete)."""
        user: User = self.get_object()
        UserService.delete_account(user)
        return Response(
            data={"detail": gettext("Account was deleted.")},
            status=HTTP_200_OK,
        )
