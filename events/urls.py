"""URL routes for events and event registration actions."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from events.views import EventViewSet
from registrations.views import RegisterForEventView

app_name = "events"

router = DefaultRouter()
router.register("", EventViewSet, basename="event")

urlpatterns = [
    path("<uuid:pk>/register/", RegisterForEventView.as_view(), name="event-register"),
    path("", include(router.urls)),
]
