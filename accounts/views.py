"""Views for user registration, JWT token lifecycle, and profile retrieval."""

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.permissions import IsActiveAuthenticated
from accounts.serializers import (
    CustomTokenObtainPairSerializer,
    RegisterSerializer,
    UserProfileSerializer,
)


@extend_schema(
    tags=["Auth"],
    summary="Register a new user account",
    description=(
        "Creates a new active user with the default `USER` role. "
        "Email and username must be unique. Passwords are validated against "
        "Django password validators and securely hashed before storage."
    ),
    responses={
        201: OpenApiResponse(
            response=UserProfileSerializer,
            description="User account created successfully.",
        ),
        400: OpenApiResponse(description="Validation error (duplicate email/username, weak password, etc.)."),
        429: OpenApiResponse(description="Too many requests."),
    },
    examples=[
        OpenApiExample(
            "Register Request",
            value={
                "username": "jane_doe",
                "email": "jane@example.com",
                "first_name": "Jane",
                "last_name": "Doe",
                "password": "StrongPassword!123",
                "password_confirm": "StrongPassword!123",
            },
            request_only=True,
        )
    ],
)
class RegisterView(generics.CreateAPIView):
    """Public endpoint to register a new USER account."""

    permission_classes = (AllowAny,)
    serializer_class = RegisterSerializer
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {
                "success": True,
                "message": "User registered successfully.",
                "data": UserProfileSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


@extend_schema(
    tags=["Auth"],
    summary="Authenticate and obtain JWT tokens",
    description=(
        "Authenticates a user via email and password and returns a JWT access token, "
        "refresh token, and basic user profile information."
    ),
    responses={
        200: OpenApiResponse(description="Authentication succeeded; returns access and refresh tokens."),
        401: OpenApiResponse(description="Invalid credentials or inactive account."),
        429: OpenApiResponse(description="Too many requests."),
    },
    examples=[
        OpenApiExample(
            "Login Request",
            value={"email": "jane@example.com", "password": "StrongPassword!123"},
            request_only=True,
        )
    ],
)
class CustomTokenObtainPairView(TokenObtainPairView):
    """Obtain JWT access and refresh token pair."""

    permission_classes = (AllowAny,)
    serializer_class = CustomTokenObtainPairSerializer
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"


@extend_schema(
    tags=["Auth"],
    summary="Refresh JWT access token",
    description=(
        "Accepts a valid refresh token and issues a new access token. "
        "With token rotation enabled, a new refresh token is issued and the old one is blacklisted."
    ),
    responses={
        200: OpenApiResponse(description="New access (and rotated refresh) token issued."),
        401: OpenApiResponse(description="Invalid, expired, or blacklisted refresh token."),
    },
)
class CustomTokenRefreshView(TokenRefreshView):
    """Refresh an expired JWT access token using a valid refresh token."""

    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"


@extend_schema(
    tags=["Auth"],
    summary="Get authenticated user profile",
    description="Returns the currently authenticated user's profile information without sensitive fields.",
    responses={
        200: UserProfileSerializer,
        401: OpenApiResponse(description="Authentication credentials were not provided or are invalid."),
    },
)
class ProfileView(generics.RetrieveAPIView):
    """Retrieve the authenticated user's profile."""

    permission_classes = (IsActiveAuthenticated,)
    serializer_class = UserProfileSerializer

    def get_object(self):
        return self.request.user
