import os
import subprocess
import sys
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import SimpleTestCase
import requests

from health_monitor import Monitor, probe
from .chat_service import ask_richie


class OperationsTests(SimpleTestCase):
    @patch("health_monitor.requests.post")
    def test_outage_retries_and_recovery(self, post):
        post.side_effect = [requests.Timeout(), Mock(status_code=204), Mock(status_code=200)]
        monitor = Monitor("https://example.invalid/hook")
        for status in ("down", "ok", "down", "down"):
            monitor.observe(status)
        post.assert_not_called()
        for status in ("down", "down", "down", "ok", "ok"):
            monitor.observe(status)
        self.assertEqual(post.call_count, 3)
        self.assertIn("recovered", post.call_args.kwargs["json"]["text"])

    @patch("health_monitor.requests.get")
    def test_probe_checks_response_body(self, get):
        get.return_value.status_code = 200
        data = dict(service="fraudlens-backend", status="ok", database="ok", ml_models="error")
        get.return_value.json.return_value = data
        self.assertEqual(probe("mock"), "degraded")
        data["ml_models"] = "ok"
        self.assertEqual(probe("mock"), "ok")
        get.side_effect = requests.Timeout()
        self.assertEqual(probe("mock"), "Timeout")

    @patch.dict(os.environ, GEMINI_API_KEY="mock")
    @patch("transactions.chat_service._build_richie_context", return_value="")
    @patch("transactions.chat_service.requests.post")
    def test_chat_recovers_without_logging_provider_content(self, post, context):
        success = Mock(status_code=200)
        success.json.return_value = {"candidates": [{"content": {"parts": [{"text": "hello"}]}}]}
        post.side_effect = [requests.Timeout("private-data"), success,
                            Mock(status_code=429, text="private-data")]
        with self.assertLogs("fraudlens.chat", "WARNING") as logs:
            self.assertEqual(ask_richie(Mock(), "test"), "hello")
            self.assertIn("try again", ask_richie(Mock(), "test"))
        self.assertNotIn("private-data", str(logs.output))
        self.assertEqual(post.call_count, 3)

    def test_production_configuration_rejects_invalid_overrides(self):
        base = dict(os.environ, FRAUDLENS_ENV="production", DJANGO_DEBUG="0",
                    DJANGO_ALLOWED_HOSTS="api.example.org", DJANGO_SECRET_KEY="x" * 64,
                    DATABASE_URL=" ", DB_ENGINE="postgres", CORS_ALLOW_ALL_ORIGINS="0",
                    DJANGO_SECURE_SSL_REDIRECT="1", DJANGO_SESSION_COOKIE_SECURE="1",
                    DJANGO_CSRF_COOKIE_SECURE="1")
        for changes, error in [
            ({"FRAUDLENS_ENV": "prodution"}, "Unknown FRAUDLENS_ENV"),
            ({"DATABASE_URL": "sqlite:///:memory:"}, "PostgreSQL connection"),
            ({"DJANGO_SESSION_COOKIE_SECURE": "0"}, "secure cookies"),
        ]:
            result = subprocess.run([sys.executable, "-B", "-c", "import config.settings"],
                                    env={**base, **changes}, cwd=settings.BASE_DIR,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
