"""Root portal and health check views."""

from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from events.models import Event
from events.services import annotated_events_queryset
from registrations.models import Registration


def api_health_check(_request):
    """Health check endpoint verifying service readiness and database connectivity."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_status = "connected"
        http_status = 200
    except DatabaseError:
        db_status = "unavailable"
        http_status = 503

    return JsonResponse(
        {
            "status": "ok" if http_status == 200 else "degraded",
            "service": "event-registration-system",
            "database": db_status,
            "version": "1.0.0",
        },
        status=http_status,
    )


def home_view(request):
    """
    Friendly landing portal for browsers with live upcoming events and API links.
    Returns JSON metadata when a client explicitly prefers application/json.
    """
    accept = request.headers.get("Accept", "")
    wants_json = "application/json" in accept and "text/html" not in accept

    if wants_json:
        return JsonResponse(
            {
                "service": "Event Registration System API",
                "version": "1.0.0",
                "status": "ok",
                "links": {
                    "swagger_ui": "/api/docs/",
                    "redoc": "/api/redoc/",
                    "openapi_schema": "/api/schema/",
                    "health": "/api/health/",
                    "events": "/api/events/",
                    "register": "/api/auth/register/",
                    "login": "/api/auth/login/",
                    "admin": "/admin/",
                },
            }
        )

    now = timezone.now()
    published_qs = annotated_events_queryset().filter(status=Event.Status.PUBLISHED)
    upcoming_events = list(
        published_qs.filter(end_datetime__gt=now).order_by("start_datetime")[:6]
    )

    context = {
        "published_count": published_qs.count(),
        "confirmed_total": Registration.objects.filter(
            status=Registration.Status.CONFIRMED
        ).count(),
        "upcoming_events": upcoming_events,
    }
    return render(request, "index.html", context)
