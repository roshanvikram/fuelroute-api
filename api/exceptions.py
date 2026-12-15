"""Consistent error envelope: ``{"error": {"code", "message", "details"}}`` for every failure."""

from __future__ import annotations

import logging
from typing import Any

from django.http import JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from routing.exceptions import FuelRouteError

logger = logging.getLogger(__name__)


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def envelope_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """DRF exception handler that wraps every error in the standard envelope."""
    if isinstance(exc, FuelRouteError):
        return Response(error_body(exc.code, exc.message, exc.details), status=exc.status_code)
    if isinstance(exc, exceptions.ValidationError):
        return Response(
            error_body("validation_error", "Invalid request parameters.", exc.detail),
            status=status.HTTP_400_BAD_REQUEST,
        )
    response = exception_handler(exc, context)
    if response is not None:
        detail = response.data.get("detail", "") if isinstance(response.data, dict) else response.data
        code = getattr(exc, "default_code", "error")
        details = {"retry_after_seconds": exc.wait} if isinstance(exc, exceptions.Throttled) else {}
        response.data = error_body(str(code), str(detail), details)
        return response
    logger.exception("Unhandled error", exc_info=exc)
    return Response(error_body("internal_error", "An unexpected error occurred."), status=500)


def json_404(request, exception=None) -> JsonResponse:
    return JsonResponse(error_body("not_found", f"No endpoint at {request.path}."), status=404)


def json_500(request) -> JsonResponse:
    return JsonResponse(error_body("internal_error", "An unexpected error occurred."), status=500)
