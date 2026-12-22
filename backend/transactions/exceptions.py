"""Security-hardened custom exception handler for FraudLens DRF API."""
import logging

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

logger = logging.getLogger("fraudlens.security")


def custom_exception_handler(exc, context):
    """Sanitizes error responses to prevent internal information leakage in production.

    - Standard DRF exceptions (ValidationError, ParseError, NotAuthenticated, etc.)
      are formatted normally with appropriate status codes.
    - Production errors log the view and exception class without exception text,
      request contents, or traceback details.
    - In local development mode with DEBUG=True, returns None to allow Django's
      detailed technical traceback page for debugging.
    """
    response = exception_handler(exc, context)

    if response is not None:
        return response

    if not getattr(settings, "IS_PRODUCTION", False) or getattr(settings, "DEBUG", False):
        return None

    set_rollback()
    view = context.get("view")
    logger.error(
        "Unhandled API exception request_id=%s view=%s type=%s",
        getattr(context.get("request"), "request_id", "-"),
        type(view).__name__ if view is not None else "UnknownView",
        type(exc).__name__,
    )
    return Response(
        {
            "detail": "An internal server error occurred. This incident has been logged.",
            "error_code": "INTERNAL_SERVER_ERROR",
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
