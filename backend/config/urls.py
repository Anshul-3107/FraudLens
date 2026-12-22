import os

from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path
from transactions.openapi import explorer, schema


def health(request):
    db_ok = False
    ml_ok = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        db_ok = True
    except Exception:
        db_ok = False

    try:
        from transactions.ml_service import advanced_decisions, get_bundle
        bundle = get_bundle()
        ml_ok = bundle is not None
        if advanced_decisions():
            from django.conf import settings
            from pathlib import Path
            from transactions.advanced_service import _bundle
            _bundle(Path(settings.ML_ARTIFACTS_DIR))
    except Exception:
        ml_ok = False

    healthy = db_ok and ml_ok
    payload = {
        "status": "ok" if healthy else "degraded",
        "service": "fraudlens-backend",
        "database": "ok" if db_ok else "error",
        "ml_models": "ok" if ml_ok else "error",
    }
    return JsonResponse(payload, status=200 if healthy else 503)


ADMIN_URL_PATH = os.environ.get("DJANGO_ADMIN_URL", "admin/").lstrip("/")

v1_patterns = [
    path("openapi.json", schema, name="openapi"),
    path("docs/", explorer, name="api-docs"),
    path("health/", health, name="health"),
    path("", include("transactions.urls")),
]

urlpatterns = [
    path(ADMIN_URL_PATH, admin.site.urls),
    path("api/v1/", include((v1_patterns, "v1"), namespace="v1")),
    path("api/", include(v1_patterns)),
]
