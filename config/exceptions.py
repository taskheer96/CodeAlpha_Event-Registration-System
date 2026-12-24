"""Structured exception handling for consistent API error responses."""

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def _extract_primary_message(detail) -> str:
    """Derive a concise, human-readable message from DRF error payloads."""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list) and detail:
        return _extract_primary_message(detail[0])
    if isinstance(detail, dict):
        if "detail" in detail:
            return _extract_primary_message(detail["detail"])
        if "non_field_errors" in detail:
            return _extract_primary_message(detail["non_field_errors"])
        for value in detail.values():
            return _extract_primary_message(value)
    return "An error occurred while processing the request."


def custom_exception_handler(exc, context):
    """
    Wrap DRF and domain errors in a predictable JSON structure:

    {
        "success": false,
        "error": {
            "code": "error_code",
            "message": "Human readable summary.",
            "details": ...
        }
    }
    """
    # Convert Django ValidationError into DRF ValidationError
    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "message_dict"):
            exc = ValidationError(detail=exc.message_dict)
        else:
            exc = ValidationError(detail=exc.messages)

    response = exception_handler(exc, context)

    if response is None:
        if isinstance(exc, IntegrityError):
            logger.warning("Database integrity error: %s", exc)
            return Response(
                {
                    "success": False,
                    "error": {
                        "code": "conflict",
                        "message": "The request conflicts with existing database constraints.",
                        "details": None,
                    },
                },
                status=status.HTTP_409_CONFLICT,
            )

        logger.exception("Unhandled server exception: %s", exc)
        return Response(
            {
                "success": False,
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected internal error occurred.",
                    "details": None,
                },
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    code = "error"
    if isinstance(exc, APIException):
        default_code = getattr(exc, "default_code", None)
        if default_code:
            code = str(default_code)
    elif isinstance(exc, Http404):
        code = "not_found"

    raw_data = response.data
    message = _extract_primary_message(raw_data)

    details = raw_data if isinstance(raw_data, (dict, list)) else None
    if isinstance(details, dict) and set(details.keys()) == {"detail"}:
        details = None
    if isinstance(details, dict) and "code" in details and isinstance(details["code"], str):
        code = details["code"]

    response.data = {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "details": details,
        },
    }
    return response
