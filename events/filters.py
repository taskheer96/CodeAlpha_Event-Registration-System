"""FilterSet for discovering events by category, location, date, and status."""

import django_filters

from events.models import Event


class EventFilter(django_filters.FilterSet):
    """Flexible filtering for event list queries."""

    category = django_filters.CharFilter(field_name="category", lookup_expr="iexact")
    location = django_filters.CharFilter(field_name="location", lookup_expr="icontains")
    date = django_filters.DateFilter(field_name="start_datetime", lookup_expr="date")
    date_from = django_filters.DateTimeFilter(field_name="start_datetime", lookup_expr="gte")
    date_to = django_filters.DateTimeFilter(field_name="start_datetime", lookup_expr="lte")
    status = django_filters.ChoiceFilter(field_name="status", choices=Event.Status.choices)

    class Meta:
        model = Event
        fields = ("category", "location", "date", "date_from", "date_to", "status")
