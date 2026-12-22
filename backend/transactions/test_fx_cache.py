from concurrent.futures import Future, ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from .fx import cached_rates


class QuoteCacheTests(SimpleTestCase):
    def test_simultaneous_misses_share_provider_call(self):
        ready = Barrier(8, timeout=5)

        class WaitingFuture(Future):
            def result(self, timeout=None):
                ready.wait()
                return super().result(timeout=5)

        def fetch():
            ready.wait()
            return {"rate": 85}

        provider = Mock(side_effect=fetch)
        with patch("transactions.fx.Future", WaitingFuture), patch("transactions.fx.cache") as cache:
            cache.get.return_value = None
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(
                    lambda _: cached_rates("same-day", provider, lambda data: 3600), range(8)
                ))
            self.assertEqual(results, [{"rate": 85}] * 8)
            provider.assert_called_once()
            cache.set.assert_called_once_with("same-day", {"rate": 85}, timeout=3600)

    def test_failed_lookup_releases_key_for_retry(self):
        provider = Mock(side_effect=[ValueError, {}])
        with patch("transactions.fx.cache") as cache:
            cache.get.return_value = None
            with self.assertRaises(ValueError):
                cached_rates("retry", provider, lambda data: 300)
            self.assertEqual(cached_rates("retry", provider, lambda data: 300), {})
            cache.set.assert_called_once_with("retry", {}, timeout=300)
