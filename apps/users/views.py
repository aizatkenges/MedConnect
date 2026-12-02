from typing import Any

from django.utils.translation import gettext

from rest_framework.decorators import action
from rest_framework.mixins import RetrieveModelMixin
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import BaseSerializer
from rest_framework.status import HTTP_200_OK, HTTP_201_CREATED
from rest_framework.viewsets import GenericViewSet
from rest_framework_simplejwt.tokens import RefreshToken

from apps.users.throttles import LoginThrottle, RegisterThrottle
from apps.users.models import User
from apps.users.permissions import IsUserOwner
from apps.users.serializers import (
    UserLoginSerializer,
    UserRegisterSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from apps.users.services import UserService


class UserViewSet(RetrieveModelMixin, GenericViewSet):

    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = (IsAuthenticated, IsUserOwner)
    http_method_names = ("get", "post", "put", "patch", "delete", "head", "options")

    def get_throttles(self) -> list:
        if self.action == "login":
            return [LoginThrottle()]
        if self.action == "register":
            return [RegisterThrottle()]
        return super().get_throttles()

    def get_serializer_class(self) -> type[BaseSerializer]:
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
    def register(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        serializer: UserRegisterSerializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user: User = serializer.save()
        return DRFResponse(UserSerializer(user).data, status=HTTP_201_CREATED)

    @action(
        methods=("POST",),
        detail=False,
        url_path="login",
        permission_classes=(AllowAny,),
    )
    def login(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        serializer: UserLoginSerializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user: User = serializer.validated_data["user"]

        refresh: RefreshToken = RefreshToken.for_user(user)
        return DRFResponse(
            data={
                "id": user.pk,
                "email": user.email,
                "role": user.role,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=HTTP_200_OK,
        )

    @action(
        methods=("GET",),
        detail=False,
        url_path="me",
        permission_classes=(IsAuthenticated,),
    )
    def me(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        return DRFResponse(UserSerializer(request.user).data)

    def update(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        user: User = self.get_object()
        serializer: UserUpdateSerializer = self.get_serializer(
            user, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        updated: User = serializer.save()
        return DRFResponse(UserSerializer(updated).data)

    def partial_update(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        user: User = self.get_object()
        UserService.delete_account(user)
        return DRFResponse(
            data={"detail": gettext("Account was deleted.")},
            status=HTTP_200_OK,
        )
