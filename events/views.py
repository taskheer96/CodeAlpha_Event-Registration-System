"""Views for event discovery and organizer-managed event lifecycle."""

import uuid

from django.db.models import Q
from django.http import Http404
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.response import Response

from events.filters import EventFilter
from events.models import Event
from events.permissions import EventPermission
from events.serializers import (
    EventDetailSerializer,
    EventListSerializer,
    EventWriteSerializer,
)
from events.services import (
    annotated_events_queryset,
    cancel_or_delete_event,
    create_event,
    update_event,
)


@extend_schema_view(
    list=extend_schema(
        tags=["Events"],
        summary="List events",
        description=(
            "Returns a paginated list of published events. Authenticated organizers also see "
            "their own non-published events, and admins see all events. "
            "Supports filtering (`category`, `location`, `date`, `date_from`, `date_to`, `status`), "
            "title search (`search`), and sorting (`ordering`)."
        ),
        responses={200: EventListSerializer(many=True)},
    ),
    retrieve=extend_schema(
        tags=["Events"],
        summary="Get event details",
        description="Returns full event information including organizer details and seat availability.",
        responses={
            200: EventDetailSerializer,
            404: OpenApiResponse(description="Event not found or not publicly visible."),
        },
    ),
    create=extend_schema(
        tags=["Events"],
        summary="Create an event",
        description="Allows authorized `ORGANIZER` or `ADMIN` users to create a new event.",
        request=EventWriteSerializer,
        responses={
            201: EventDetailSerializer,
            400: OpenApiResponse(description="Validation error."),
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="Organizer or admin role required."),
        },
        examples=[
            OpenApiExample(
                "Create Event Request",
                value={
                    "title": "Python Backend Architecture Summit 2027",
                    "description": "Deep dive into scalable APIs, databases, and distributed systems.",
                    "category": "Technology",
                    "venue": "Grand Tech Hall",
                    "location": "Bengaluru",
                    "start_datetime": "2027-06-15T09:00:00Z",
                    "end_datetime": "2027-06-15T17:00:00Z",
                    "registration_deadline": "2027-06-10T23:59:59Z",
                    "capacity": 150,
                    "status": "PUBLISHED",
                },
                request_only=True,
            )
        ],
    ),
    update=extend_schema(
        tags=["Events"],
        summary="Replace an event",
        description="Allows the owning organizer or an admin to fully update an event.",
        request=EventWriteSerializer,
        responses={
            200: EventDetailSerializer,
            400: OpenApiResponse(description="Validation error."),
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="Forbidden: not the event organizer."),
            404: OpenApiResponse(description="Event not found."),
        },
    ),
    partial_update=extend_schema(
        tags=["Events"],
        summary="Partially update an event",
        description="Allows the owning organizer or an admin to update specific event fields.",
        request=EventWriteSerializer,
        responses={
            200: EventDetailSerializer,
            400: OpenApiResponse(description="Validation error."),
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="Forbidden: not the event organizer."),
            404: OpenApiResponse(description="Event not found."),
        },
    ),
    destroy=extend_schema(
        tags=["Events"],
        summary="Cancel or remove an event",
        description=(
            "Preserves registration history. Published events or events with registrations are "
            "soft-cancelled (`status` set to `CANCELLED`, returning `200 OK`). Empty draft events "
            "with no registrations are deleted (`204 No Content`)."
        ),
        responses={
            200: OpenApiResponse(
                response=EventDetailSerializer,
                description="Event soft-cancelled to preserve registration history.",
            ),
            204: OpenApiResponse(description="Empty draft event deleted."),
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="Forbidden: not the event organizer."),
            404: OpenApiResponse(description="Event not found."),
        },
    ),
)
class EventViewSet(viewsets.ModelViewSet):
    """REST ViewSet for event discovery and organizer-scoped event management."""

    permission_classes = (EventPermission,)
    filterset_class = EventFilter
    search_fields = ("title",)
    ordering_fields = ("start_datetime", "registration_deadline", "created_at", "title")
    ordering = ("start_datetime",)

    def get_queryset(self):
        qs = annotated_events_queryset()
        user = self.request.user

        # For mutating actions, return the full queryset so DRF can enforce
        # 403 Forbidden via object permissions instead of masking with 404.
        if self.action in {"update", "partial_update", "destroy"}:
            return qs

        if user and user.is_authenticated and user.is_active:
            if user.is_admin_role:
                return qs
            if user.is_organizer_role:
                return qs.filter(Q(status=Event.Status.PUBLISHED) | Q(organizer=user))

        return qs.filter(status=Event.Status.PUBLISHED)

    def get_serializer_class(self):
        if self.action == "list":
            return EventListSerializer
        if self.action in {"create", "update", "partial_update"}:
            return EventWriteSerializer
        return EventDetailSerializer

    def get_object(self):
        lookup_value = self.kwargs.get(self.lookup_url_kwarg or self.lookup_field)
        try:
            uuid.UUID(str(lookup_value))
        except (ValueError, TypeError) as exc:
            raise Http404("Event not found.") from exc
        return super().get_object()

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = create_event(organizer=request.user, validated_data=serializer.validated_data)
        hydrated = annotated_events_queryset().get(pk=event.pk)
        return Response(
            EventDetailSerializer(hydrated).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        updated = update_event(event=instance, validated_data=serializer.validated_data)
        hydrated = annotated_events_queryset().get(pk=updated.pk)
        return Response(EventDetailSerializer(hydrated).data, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        deleted, already_cancelled, event = cancel_or_delete_event(event=instance)
        if deleted:
            return Response(status=status.HTTP_204_NO_CONTENT)
        hydrated = annotated_events_queryset().get(pk=event.pk)
        message = (
            "This event is already cancelled."
            if already_cancelled
            else "Event cancelled to preserve registration history."
        )
        return Response(
            {
                "success": True,
                "message": message,
                "data": EventDetailSerializer(hydrated).data,
            },
            status=status.HTTP_200_OK,
        )
