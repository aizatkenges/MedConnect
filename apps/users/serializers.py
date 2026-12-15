"""Serializers of the users app."""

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
    """Check the email and the password of the user."""

    email = EmailField(max_length=User.EMAIL_MAX_LENGTH)
    password = CharField(write_only=True)

    def validate_email(self, value: str) -> str:
        """Make the email lowercase."""
        return value.lower()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Find the user and check the password and the activity."""
        user: User | None = User.objects.filter(email=attrs["email"]).first()

        # One message for every problem: unknown email, wrong password
        # or deactivated account. So nobody can guess which emails exist.
        if (
            user is None
            or not user.is_active
            or not user.check_password(attrs["password"])
        ):
            raise ValidationError(
                {"detail": [gettext("Incorrect email or password.")]}
            )

        attrs["user"] = user
        return attrs


class UserSerializer(ModelSerializer):
    """Read-only representation of the user."""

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
    """Validate the data of a new account and create it."""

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
        """Check that the email was never used, even by a deleted user."""
        value = value.lower()
        if User.all_objects.filter(email=value).exists():
            raise ValidationError(
                gettext("A user with this email already exists.")
            )
        return value

    def validate_password(self, value: str) -> str:
        """Check the password with the Django password validators."""
        validate_password(value)
        return value

    def create(self, validated_data: dict[str, Any]) -> User:
        """Create the user through the business layer."""
        return UserService.register(validated_data)


class UserUpdateSerializer(ModelSerializer):
    """Validate the fields of the profile which the user can change."""

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "phone",
            "preferred_language",
        )

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        """Update the profile through the business layer."""
        return UserService.update_profile(instance, validated_data)
