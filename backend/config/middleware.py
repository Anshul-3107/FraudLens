"""Security and CORS Middleware for FraudLens."""
import logging
from http import HTTPStatus
from time import perf_counter
from uuid import uuid4

from django.conf import settings
from django.http import HttpResponse
from django.utils.cache import patch_cache_control, patch_vary_headers


requests_logger = logging.getLogger("fraudlens.requests")


class ApiRequestMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def process_template_response(self, request, response):
        # Format DRF failures before rendering, including explicit 400 responses.
        if not hasattr(request, "request_id") or not hasattr(response, "data") or response.status_code < 400:
            return response
        patch_vary_headers(response, ("X-Error-Format",))
        if request.headers.get("X-Error-Format") != "standard":
            return response
        body = response.data
        fields = body if isinstance(body, dict) else {"non_field_errors": body}
        status = HTTPStatus(response.status_code)
        detail = fields.get("detail") or fields.get("error")
        response.data = {
            "status": status.value,
            "code": fields.get("error_code", status.name),
            "detail": detail if isinstance(detail, str) else status.phrase,
            "request_id": request.request_id,
            "errors": {k: v for k, v in fields.items() if k not in ("detail", "error", "error_code")},
        }
        return response

    def __call__(self, request):
        if not request.path_info.startswith("/api/"):
            return self.get_response(request)
        request.request_id = uuid4().hex
        start = perf_counter()
        response = self.get_response(request)
        elapsed = (perf_counter() - start) * 1000
        response["X-Request-ID"] = request.request_id
        match = getattr(request, "resolver_match", None)
        route = getattr(match, "route", None) or "unresolved"
        method = request.method if request.method in {
            "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"
        } else "OTHER"
        level = logging.INFO
        if response.status_code >= 500:
            level = logging.ERROR
        elif response.status_code == 429 or elapsed >= 1000:
            level = logging.WARNING
        requests_logger.log(
            level, "request_id=%s method=%s route=%s status=%d duration_ms=%.2f",
            request.request_id, method, route, response.status_code, elapsed,
        )
        return response


class SimpleCorsMiddleware:
    """Lightweight, zero-dependency CORS middleware.

    Activated when CORS_ALLOWED_ORIGINS or CORS_ALLOW_ALL_ORIGINS is configured.
    Handles OPTIONS preflight and sets standard CORS headers.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "OPTIONS" and "HTTP_ACCESS_CONTROL_REQUEST_METHOD" in request.META:
            response = HttpResponse()
            self._add_cors_headers(request, response)
            return response

        response = self.get_response(request)
        route_name = getattr(request.resolver_match, "url_name", None)
        if request.path_info.startswith("/api/") and route_name not in ("health", "exchange-rates"):
            patch_cache_control(response, private=True, no_store=True)
            patch_vary_headers(response, ("Authorization", "Cookie"))
        self._add_cors_headers(request, response)
        return response

    def _add_cors_headers(self, request, response):
        origin = request.META.get("HTTP_ORIGIN")
        if not origin:
            return

        allowed_origins = getattr(settings, "CORS_ALLOWED_ORIGINS", [])
        allow_all = getattr(settings, "CORS_ALLOW_ALL_ORIGINS", False)

        patch_vary_headers(response, ("Origin",))
        if origin in allowed_origins or allow_all:
            response["Access-Control-Expose-Headers"] = "X-Request-ID, Retry-After"

        if origin in allowed_origins:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = (
                "Accept, Authorization, Content-Type, Origin, X-CSRFToken, X-Requested-With, Idempotency-Key, X-Error-Format"
            )
            response["Access-Control-Allow-Credentials"] = "true"
            response["Access-Control-Max-Age"] = "86400"
        elif allow_all:
            response["Access-Control-Allow-Origin"] = "*"
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = (
                "Accept, Authorization, Content-Type, Origin, X-CSRFToken, X-Requested-With, Idempotency-Key, X-Error-Format"
            )
            response["Access-Control-Max-Age"] = "86400"
