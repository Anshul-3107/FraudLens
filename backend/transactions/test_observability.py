from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import Throttled


@patch("transactions.api.auth.LoginView.throttle_classes", [])
class RequestLoggingTests(SimpleTestCase):
    path = "/api/auth/login/"

    def test_throttle_keeps_retry_header_and_warns(self):
        with patch("transactions.api.auth.LoginView.post", side_effect=Throttled(wait=8)), \
                self.assertLogs("fraudlens.requests", "WARNING") as logs:
            response = self.client.post(self.path)
        self.assertEqual(response["Retry-After"], "8")
        self.assertIn("status=429", logs.output[0])

    def test_slow_request_warns(self):
        with patch("config.middleware.perf_counter", side_effect=[10, 11.25]), \
                self.assertLogs("fraudlens.requests", "WARNING") as logs:
            self.client.get(self.path)
        self.assertIn("duration_ms=1250.00", logs.output[0])

    @override_settings(CORS_ALLOWED_ORIGINS=["https://app.example"])
    def test_request_ids_are_generated_and_exposed(self):
        with self.assertLogs("fraudlens.requests") as logs:
            first = self.client.get(self.path + "?secret=private-value",
                                    HTTP_X_REQUEST_ID="private-value",
                                    HTTP_ORIGIN="https://app.example")
            second = self.client.get(self.path)
        self.assertRegex(first["X-Request-ID"], r"^[0-9a-f]{32}$")
        self.assertNotEqual(first["X-Request-ID"], second["X-Request-ID"])
        self.assertIn("X-Request-ID", first["Access-Control-Expose-Headers"])
        self.assertIn(first["X-Request-ID"], logs.output[0])
        self.assertIn("status=405", logs.output[0])
        self.assertIn("duration_ms=", logs.output[0])
        self.assertNotIn("private-value", str(logs.output))

    @override_settings(IS_PRODUCTION=True, DEBUG=False)
    def test_incident_can_be_traced_without_exception_message(self):
        with patch("transactions.api.auth.LoginView.post", side_effect=RuntimeError("private-value")), \
                self.assertLogs("fraudlens.security", "ERROR") as security, \
                self.assertLogs("fraudlens.requests", "ERROR") as access:
            response = self.client.post(self.path)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error_code"], "INTERNAL_SERVER_ERROR")
        for entries in (security.output, access.output):
            self.assertIn(response["X-Request-ID"], entries[0])
            self.assertNotIn("private-value", str(entries))

    def test_invalid_login_omits_submitted_identity(self):
        with self.assertLogs("fraudlens.security", "WARNING") as security:
            response = self.client.post(self.path, {"username": "private-value"})
        self.assertEqual(response.status_code, 400)
        self.assertIn(response["X-Request-ID"], security.output[0])
        self.assertNotIn("private-value", str(security.output))
