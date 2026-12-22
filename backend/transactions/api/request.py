"""Request metadata for API audit logging."""
import logging

logger = logging.getLogger("fraudlens.security")


def request_id(request):
    return getattr(request, "request_id", "-")
