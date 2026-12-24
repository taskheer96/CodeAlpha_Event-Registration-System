"""Domain-specific API exceptions for registration workflows."""

from rest_framework import status
from rest_framework.exceptions import APIException


class DuplicateRegistrationError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "You already have an active registration for this event."
    default_code = "duplicate_registration"


class EventFullError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This event has reached its maximum capacity."
    default_code = "event_full"


class EventNotAvailableError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Registration is not available for this event."
    default_code = "event_not_available"


class RegistrationDeadlinePassedError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "The registration deadline for this event has passed."
    default_code = "registration_deadline_passed"


class RegistrationAlreadyCancelledError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This registration has already been cancelled."
    default_code = "registration_already_cancelled"
