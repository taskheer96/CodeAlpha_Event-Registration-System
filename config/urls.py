"""Root URL configuration for the Event Registration System."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from config.views import api_health_check, home_view

admin.site.site_header = "Event Registration System"
admin.site.site_title = "Event Registration Admin"
admin.site.index_title = "Platform Management & Registration Oversight"

urlpatterns = [
    path("", home_view, name="home"),
    path("admin/", admin.site.urls),
    path("api/health/", api_health_check, name="api-health"),
    # Authentication & user profile
    path("api/auth/", include("accounts.urls")),
    # Events & event registration action
    path("api/events/", include("events.urls")),
    # Registrations management
    path("api/registrations/", include("registrations.urls")),
    # OpenAPI / Swagger documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
]
