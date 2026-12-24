"""Views for atomic event registration, listing, detail inspection, and cancellation."""

from django.db.models import Count, Q
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.permissions import IsActiveAuthenticated
from events.models import Event
from registrations.models import Registration
from registrations.permissions import IsRegistrationOwnerOrAdmin
from registrations.serializers import RegistrationSerializer
from registrations.services import cancel_registration, register_user_for_event


def _base_registrations_queryset(queryset):
    """Eagerly load user, event, and organizer relations to avoid N+1 queries."""
    return queryset.select_related("user", "event", "event__organizer")


def _hydrate_event_confirmed_counts(registrations):
    """Populate _confirmed_registrations on embedded Event objects in one query."""
    reg_list = list(registrations)
    event_ids = {reg.event_id for reg in reg_list}
    if not event_ids:
        return reg_list
    counts = dict(
        Event.objects.filter(pk__in=event_ids)
        .annotate(
            confirmed_total=Count(
                "registrations",
                filter=Q(registrations__status=Registration.Status.CONFIRMED),
            )
        )
        .values_list("pk", "confirmed_total")
    )
    for reg in reg_list:
        reg.event._confirmed_registrations = counts.get(reg.event_id, 0)
    return reg_list


@extend_schema(
    tags=["Registrations"],
    summary="Register for an event",
    description=(
        "Atomically registers the authenticated user for the specified event. "
        "Validates event status, registration deadline, seat availability, and prevents "
        "duplicate active registrations even under concurrent requests."
    ),
    request=None,
    responses={
        201: OpenApiResponse(
            response=RegistrationSerializer,
            description="Registration confirmed successfully.",
        ),
        400: OpenApiResponse(description="Event unavailable, cancelled, ended, or deadline passed."),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Event not found."),
        409: OpenApiResponse(description="Event is full or user already has an active registration."),
        429: OpenApiResponse(description="Too many registration requests."),
    },
)
class RegisterForEventView(APIView):
    """POST /api/events/{id}/register/"""

    permission_classes = (IsActiveAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "registration"

    def post(self, request, pk):
        registration = register_user_for_event(user=request.user, event_id=pk)
        return Response(
            {
                "success": True,
                "message": "Event registration confirmed.",
                "data": RegistrationSerializer(registration).data,
            },
            status=status.HTTP_201_CREATED,
        )


@extend_schema(
    tags=["Registrations"],
    summary="List authenticated user's registrations",
    description=(
        "Returns a paginated list of all registrations belonging to the authenticated user. "
        "Supports filtering by `status` (`CONFIRMED` or `CANCELLED`)."
    ),
    parameters=[
        OpenApiParameter(
            name="status",
            type=str,
            location=OpenApiParameter.QUERY,
            required=False,
            enum=[choice for choice, _ in Registration.Status.choices],
            description="Filter registrations by status (CONFIRMED or CANCELLED).",
        ),
    ],
    responses={
        200: RegistrationSerializer(many=True),
        401: OpenApiResponse(description="Authentication required."),
    },
)
class MyRegistrationsView(generics.ListAPIView):
    """GET /api/registrations/my/"""

    permission_classes = (IsActiveAuthenticated,)
    serializer_class = RegistrationSerializer
    filterset_fields = ("status",)
    ordering = ("-registration_date",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Registration.objects.none()
        return _base_registrations_queryset(
            Registration.objects.filter(user=self.request.user)
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            hydrated = _hydrate_event_confirmed_counts(page)
            serializer = self.get_serializer(hydrated, many=True)
            return self.get_paginated_response(serializer.data)

        hydrated = _hydrate_event_confirmed_counts(queryset)
        serializer = self.get_serializer(hydrated, many=True)
        return Response(serializer.data)


@extend_schema(
    tags=["Registrations"],
    summary="Get registration details",
    description=(
        "Returns details for a specific registration. Accessible only by the registration owner "
        "or an administrator."
    ),
    responses={
        200: RegistrationSerializer,
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Forbidden: registration belongs to another user."),
        404: OpenApiResponse(description="Registration not found."),
    },
)
class RegistrationDetailView(generics.RetrieveAPIView):
    """GET /api/registrations/{id}/"""

    permission_classes = (IsActiveAuthenticated, IsRegistrationOwnerOrAdmin)
    serializer_class = RegistrationSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Registration.objects.none()
        return _base_registrations_queryset(Registration.objects.all())

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        _hydrate_event_confirmed_counts([instance])
        serializer = self.get_serializer(instance)
        return Response(serializer.data)


@extend_schema(
    tags=["Registrations"],
    summary="Cancel a registration",
    description=(
        "Atomically cancels a CONFIRMED registration, releasing the reserved seat "
        "while preserving the registration record for audit history."
    ),
    responses={
        200: OpenApiResponse(
            response=RegistrationSerializer,
            description="Registration cancelled successfully and seat released.",
        ),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Forbidden: registration belongs to another user."),
        404: OpenApiResponse(description="Registration not found."),
        409: OpenApiResponse(description="Registration is already cancelled."),
    },
)
class CancelRegistrationView(APIView):
    """DELETE /api/registrations/{id}/cancel/"""

    permission_classes = (IsActiveAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "registration"

    def delete(self, request, pk):
        registration = cancel_registration(user=request.user, registration_id=pk)
        return Response(
            {
                "success": True,
                "message": "Registration cancelled and seat released.",
                "data": RegistrationSerializer(registration).data,
            },
            status=status.HTTP_200_OK,
        )
