from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APITestCase
from rest_framework.throttling import SimpleRateThrottle

from .models import RateLimitBucket
from .throttling import ApiThrottle


class RateTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @patch.dict(SimpleRateThrottle.THROTTLE_RATES, auth_login="1/minute", anon="2/minute")
    def test_ip_and_endpoint_limits(self):
        def post(path, forwarded):
            return self.client.post("/api/auth/" + path + "/", {}, format="json",
                                    HTTP_X_FORWARDED_FOR=forwarded)

        self.assertEqual(post("login", "192.0.2.1").status_code, 400)
        blocked = post("login", "192.0.2.2")
        self.assertEqual(blocked.status_code, 429)
        self.assertGreater(int(blocked["Retry-After"]), 0)
        self.assertEqual(post("register", "192.0.2.2").status_code, 400)
        self.assertEqual(post("register", "192.0.2.2").status_code, 429)

    @patch.dict(SimpleRateThrottle.THROTTLE_RATES, payment="1/minute", notification="1/minute")
    def test_per_user_action_limits(self):
        for pk in (31, 32):
            self.client.force_authenticate(SimpleNamespace(pk=pk, is_authenticated=True))
            for path in ("/api/transactions/", "/api/transactions/process_notification/"):
                self.assertEqual(self.client.post(path, {}, format="json").status_code, 400)
                self.assertEqual(self.client.post(path, {}, format="json").status_code, 429)

    @patch.dict(SimpleRateThrottle.THROTTLE_RATES, user="2/minute")
    def test_rolling_expiry(self):
        history = {}
        throttle = ApiThrottle()
        for now, expected in [(0, 0), (12, 0), (59, 1), (60, 0), (61, 11)]:
            throttle._update(history, ["user"], now)
            self.assertEqual(throttle.wait(), expected)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
@override_settings(SHARED_RATE_LIMITS=True)
class ConcurrentRateTests(TransactionTestCase):
    @patch.dict(SimpleRateThrottle.THROTTLE_RATES, payment="3/minute")
    def test_simultaneous_first_requests(self):
        barrier = Barrier(10)
        request = SimpleNamespace(user=SimpleNamespace(pk=11, is_authenticated=True))
        view = SimpleNamespace(throttle_scope="payment")
        RateLimitBucket.objects.create(key="expired", expires_at=0)

        def attempt(_):
            try:
                barrier.wait(timeout=10)
                return ApiThrottle().allow_request(request, view)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=10) as pool:
            self.assertEqual(sum(pool.map(attempt, range(10))), 3)
        self.assertEqual(len(RateLimitBucket.objects.get().history["user"]), 3)
