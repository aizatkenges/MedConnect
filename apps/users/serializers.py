from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext

from rest_framework.serializers import (
    CharField,
    EmailField,
    ModelSerializer,
    Serializer,
    ValidationError,
)

from apps.users.models import User
from apps.users.services import UserService


class UserLoginSerializer(Serializer):

    email = EmailField(max_length=User.EMAIL_MAX_LENGTH)
    password = CharField(write_only=True)

    def validate_email(self, value: str) -> str:
        return value.lower()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        user: User | None = User.objects.filter(email=attrs["email"]).first()

        if not user or not user.check_password(attrs["password"]):
            raise ValidationError(
                {"detail": [gettext("Incorrect email or password.")]}
            )
        if not user.is_active:
            raise ValidationError(
                {"detail": [gettext("This account is deactivated.")]}
            )

        attrs["user"] = user
        return attrs


class UserSerializer(ModelSerializer):

    class Meta:

        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "phone",
            "preferred_language",
        )
        read_only_fields = fields


class UserRegisterSerializer(ModelSerializer):

    password = CharField(write_only=True, min_length=8)

    class Meta:

        model = User
        fields = (
            "email",
            "password",
            "first_name",
            "last_name",
            "role",
            "phone",
            "preferred_language",
        )

    def validate_email(self, value: str) -> str:
        value = value.lower()
        if User.all_objects.filter(email=value).exists():
            raise ValidationError(gettext("A user with this email already exists."))
        return value

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def create(self, validated_data: dict[str, Any]) -> User:
        return UserService.register(validated_data)


class UserUpdateSerializer(ModelSerializer):

    class Meta:

        model = User
        fields = (
            "first_name",
            "last_name",
            "phone",
            "preferred_language",
        )

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        return UserService.update_profile(instance, validated_data)
