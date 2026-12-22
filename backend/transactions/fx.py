"""Event-date FX quotes for offline-compatible USD scoring."""
from concurrent.futures import Future
from http.client import HTTPException
from threading import Lock
import json
import logging
import math
from datetime import date, timedelta, timezone
from urllib.request import urlopen

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)
FALLBACK = {"USD": 1., "INR": 86.50, "EUR": .92, "GBP": .79,
            "CAD": 1.38, "AUD": 1.54, "JPY": 152.}


def cache_read(key):
    try:
        return cache.get(key)
    except Exception as exc:
        logger.warning("FX cache read failed (%s)", type(exc).__name__)
        return None


def cache_write(key, data, timeout):
    try:
        cache.set(key, data, timeout=timeout)
    except Exception as exc:
        logger.warning("FX cache write failed (%s)", type(exc).__name__)


_pending = {}
_pending_lock = Lock()


def cached_rates(key, fetch, ttl):
    """Share one public quote lookup per key within a worker, even on cache failure."""
    with _pending_lock:
        pending = _pending.get(key)
        leader = pending is None
        if leader:
            pending = _pending[key] = Future()
    if not leader:
        return pending.result()
    try:
        data = cache_read(key)
        if data is None:
            data = fetch()
            cache_write(key, data, ttl(data))
        pending.set_result(data)
        return data
    except BaseException as exc:
        pending.set_exception(exc)
        raise
    finally:
        with _pending_lock:
            del _pending[key]


def valid_rate(value):
    return type(value) in (float, int) and 1e-6 <= value <= 1e6 and math.isfinite(value)


def cached_quote(data, currency, day):
    try:
        quoted = date.fromisoformat(data["date"])
        rate = data["rates"][currency]
        if valid_rate(rate) and timedelta(0) <= day - quoted <= timedelta(days=7):
            return {"rate": rate, "source": "frankfurter", "date": quoted.isoformat()}
    except (KeyError, TypeError, ValueError):
        pass
    return None


def _fetch_daily(day):
    try:
        with urlopen(f"https://api.frankfurter.dev/v1/{day}?base=USD", timeout=2) as response:
            payload = json.load(response)
        quoted = date.fromisoformat(payload["date"])
        if payload["base"] != "USD" or not timedelta(0) <= day - quoted <= timedelta(days=7):
            raise ValueError("Unexpected quote base or date")
        rates = {}
        for code, value in payload["rates"].items():
            if code in FALLBACK and valid_rate(value):
                rates[code] = value
        data = {"date": quoted.isoformat(), "rates": rates} if rates else {}
    except (HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        logger.warning("FX lookup failed for %s (%s)", day, type(exc).__name__)
        data = {}
    return data


def snapshot(currency, occurred_at):
    if currency == "USD":
        return {"rate": 1., "source": "identity"}
    if currency not in FALLBACK:
        raise ValueError("Unsupported scoring currency")
    day = occurred_at.astimezone(timezone.utc).date()
    key = f"ml-fx-usd-v1-{day}"
    data = cached_rates(key, lambda: _fetch_daily(day), lambda rates: 3600 if rates else 300)
    quote = cached_quote(data, currency, day)
    if quote:
        return quote
    logger.warning("Using benchmark FX for %s on %s", currency, day)
    return {"rate": FALLBACK[currency], "source": "fallback"}


def historical_usd(amount, currency, source, fx):
    """Never make network calls while replaying history."""
    if fx is not None:
        if isinstance(fx, dict) and valid_rate(fx.get("rate")):
            return float(amount) / fx["rate"]
        logger.warning("Ignoring history row with invalid FX snapshot")
        return None
    # Old Flutter manual entries were converted client-side and tagged INR.
    if source == "simulated" or (not fx and settings.ML_LEGACY_UPLOAD_USD
            and source in ("upload", "aa_sandbox") and currency == "INR"):
        return float(amount)
    rate = FALLBACK.get(currency)
    return float(amount) / rate if rate else None
