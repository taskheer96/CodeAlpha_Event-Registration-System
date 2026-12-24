"""URL routes for registration management endpoints."""

from django.urls import path

from registrations.views import (
    CancelRegistrationView,
    MyRegistrationsView,
    RegistrationDetailView,
)

app_name = "registrations"

urlpatterns = [
    path("my/", MyRegistrationsView.as_view(), name="my-registrations"),
    path("<uuid:pk>/", RegistrationDetailView.as_view(), name="registration-detail"),
    path("<uuid:pk>/cancel/", CancelRegistrationView.as_view(), name="registration-cancel"),
]
