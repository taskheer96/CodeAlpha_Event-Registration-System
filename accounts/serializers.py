"""Serializers for user registration, JWT login, and profile management."""

from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.settings import api_settings

from accounts.models import User


class UserSummarySerializer(serializers.ModelSerializer):
    """Safe, minimal representation of a user (e.g., event organizer)."""

    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ("id", "username", "first_name", "last_name", "full_name")
        read_only_fields = fields


class UserProfileSerializer(serializers.ModelSerializer):
    """Authenticated user profile representation. Sensitive and privilege fields are read-only."""

    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "role",
            "is_active",
            "date_joined",
        )
        read_only_fields = ("id", "email", "role", "is_active", "date_joined", "full_name")


class RegisterSerializer(serializers.ModelSerializer):
    """Public user registration serializer with strict mass-assignment protection."""

    password = serializers.CharField(
        write_only=True,
        required=True,
        max_length=128,
        style={"input_type": "password"},
        trim_whitespace=False,
    )
    password_confirm = serializers.CharField(
        write_only=True,
        required=True,
        max_length=128,
        style={"input_type": "password"},
        trim_whitespace=False,
    )

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "password",
            "password_confirm",
            "role",
            "date_joined",
        )
        # Role is strictly read-only on public registration to prevent privilege escalation.
        read_only_fields = ("id", "role", "date_joined")

    def validate_email(self, value: str) -> str:
        normalized = User.objects.normalize_email(value).lower().strip()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_username(self, value: str) -> str:
        cleaned = value.strip()
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("A user with this username already exists.")
        return cleaned

    def validate(self, attrs: dict) -> dict:
        password = attrs.get("password")
        password_confirm = attrs.get("password_confirm")

        if password != password_confirm:
            raise serializers.ValidationError(
                {"password_confirm": "Password confirmation does not match password."}
            )

        # Explicitly reject attempts to self-assign privileged roles via extra payload keys
        raw_role = self.initial_data.get("role")
        if raw_role is not None and str(raw_role).upper() != User.Role.USER:
            raise serializers.ValidationError(
                {"role": "Privileged roles cannot be self-assigned during registration."}
            )

        candidate_user = User(
            email=attrs.get("email", ""),
            username=attrs.get("username", ""),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        validate_password(password, user=candidate_user)
        return attrs

    def create(self, validated_data: dict) -> User:
        validated_data.pop("password_confirm", None)
        password = validated_data.pop("password")
        return User.objects.create_user(
            password=password,
            role=User.Role.USER,
            **validated_data,
        )


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """JWT login serializer returning access/refresh tokens plus safe user profile data."""

    username_field = User.USERNAME_FIELD

    @classmethod
    def get_token(cls, user: User):
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        return token

    def validate(self, attrs: dict) -> dict:
        raw_email = attrs.get(self.username_field, "")
        raw_password = attrs.get("password", "")

        if not isinstance(raw_email, str) or not isinstance(raw_password, str):
            raise AuthenticationFailed(
                detail="Invalid email or password.",
                code="invalid_credentials",
            )

        # Prevent PBKDF2 hashing DoS via excessively long passwords
        if len(raw_password) > 128:
            raise AuthenticationFailed(
                detail="Invalid email or password.",
                code="invalid_credentials",
            )

        email = raw_email.strip().lower()
        password = raw_password

        # Provide explicit feedback for inactive accounts when credentials match
        existing_user = User.objects.filter(email__iexact=email).first()
        if existing_user is not None and not existing_user.is_active:
            if existing_user.check_password(password):
                raise AuthenticationFailed(
                    detail="This account is inactive. Please contact an administrator.",
                    code="account_inactive",
                )

        user = authenticate(
            request=self.context.get("request"),
            username=email,
            password=password,
        )
        if user is None:
            raise AuthenticationFailed(
                detail="Invalid email or password.",
                code="invalid_credentials",
            )

        self.user = user
        refresh = self.get_token(self.user)
        if api_settings.UPDATE_LAST_LOGIN:
            update_last_login(None, self.user)

        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "user": UserProfileSerializer(self.user).data,
        }
