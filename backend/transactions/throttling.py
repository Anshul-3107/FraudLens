"""Rolling request windows shared by all workers using PostgreSQL."""
import random
import threading
import time

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils.crypto import salted_hmac
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle

from .models import RateLimitBucket


_local_lock = threading.Lock()


class ApiThrottle(BaseThrottle):
    retry = None

    def allow_request(self, request, view):
        if request.user and request.user.is_authenticated:
            scope, identity = "user", request.user.pk
        else:
            scope, identity = "anon", self.get_ident(request)
        key = salted_hmac("api-limit", f"{scope}:{identity}", algorithm="sha256").hexdigest()
        action = getattr(view, "action", None)
        specific = getattr(view, "action_scopes", {}).get(action, getattr(view, "throttle_scope", None))
        scopes = [scope, specific] if specific else [scope]
        if settings.SHARED_RATE_LIMITS:
            return self._shared(key, scopes)
        with _local_lock:
            history = cache.get(key, {})
            ttl = self._update(history, scopes, time.time())
            if not self.retry:
                cache.set(key, history, ttl)
        return not self.retry

    @transaction.atomic
    def _shared(self, key, scopes):
        bucket, created = RateLimitBucket.objects.select_for_update().get_or_create(
            key=key, defaults={"expires_at": 0},
        )
        now = time.time()
        ttl = self._update(bucket.history, scopes, now)
        if not self.retry:
            bucket.expires_at = now + ttl
            bucket.save(update_fields=["history", "expires_at"])
        # Bound cleanup work and skip buckets locked by other requests.
        if created or random.randrange(100) == 0:
            expired = RateLimitBucket.objects.filter(expires_at__lte=now)
            keys = list(expired.select_for_update(skip_locked=True).values_list("pk", flat=True)[:32])
            if keys:
                expired.filter(pk__in=keys).delete()
        return not self.retry

    def _update(self, history, scopes, now):
        rates = SimpleRateThrottle.THROTTLE_RATES
        ttl = 0
        self.retry = 0
        for scope in set(history).union(scopes):
            if scope not in rates:
                del history[scope]
                continue
            count, period = rates[scope].split("/")
            limit = int(count)
            duration = {"s": 1, "m": 60, "h": 3600, "d": 86400}[period[0]]
            ttl = max(ttl, duration)
            recent = [t for t in history.get(scope, []) if t > now - duration]
            history[scope] = recent
            if scope in scopes and len(recent) >= limit:
                self.retry = max(self.retry, recent[-limit] + duration - now)
        if not self.retry:
            for scope in scopes:
                history[scope].append(now)
        return ttl

    def wait(self):
        return self.retry
