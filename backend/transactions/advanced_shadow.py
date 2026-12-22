"""Staging-only, best-effort scoring after the outermost database commit."""
import json
import logging
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path

from django.conf import settings
from django.db import connections, transaction

from .artifact_release import RELEASE
from .models import Transaction

logger = logging.getLogger(__name__)
_workers = 6 if settings.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql" else 2
_log_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=_workers, thread_name_prefix="advanced-shadow")
# Each job holds a fixed set of features and counters, never a history list.
_slots = threading.BoundedSemaphore(128)


def drain(timeout=120):
    """Wait for all workers after producers have stopped."""
    barrier = threading.Barrier(_workers, timeout=timeout)
    futures = [_pool.submit(barrier.wait) for _ in range(_workers)]
    for future in futures:
        future.result(timeout=timeout)


def enabled():
    return (settings.FRAUDLENS_ENV == "staging"
            and getattr(settings, "ADVANCED_SHADOW_ENABLED", False) is True
            and settings.ML_NORMALIZE_CURRENCY
            and getattr(settings, "FRAUDLENS_MODEL_MODE", None) == "ensemble"
            and not getattr(settings, "SHADOW_MODE_ENABLED", False))


@lru_cache(maxsize=4)
def _sink(directory, pid):
    directory.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(directory / f"events-{pid}.jsonl", maxBytes=5_000_000,
                                  backupCount=3, encoding="utf8")
    return handler


def emit(status, **metrics):
    try:
        line = json.dumps(dict(status=status, model_release=RELEASE, timestamp=time.time(), **metrics), allow_nan=False)
        with _log_lock:
            handler = _sink(Path(settings.ADVANCED_SHADOW_DIR), os.getpid())
        handler.handle(
            logging.LogRecord(__name__, logging.INFO, "", 0, line, (), None))
    except Exception as exc:
        logger.warning("Advanced shadow telemetry unavailable: %s", type(exc).__name__)


def _evaluate(pk, baseline, submitted):
    started = time.perf_counter()
    try:
        from .advanced_service import RAW_THRESHOLD, advanced_features, predict_advanced

        txn = Transaction.objects.select_related("card").get(pk=pk)
        fx = txn.scoring_fx
        if not fx or not fx.get("rate"):
            emit("missing_fx")
            return
        context = {}
        event = dict(card=txn.card, occurred_at=txn.occurred_at, merchant=txn.merchant,
                     category=txn.category, merch_lat=txn.merch_lat, merch_long=txn.merch_long)
        amount = float(txn.amount) / fx["rate"]
        capture = baseline.get("capture") or {}
        if "error" in capture:
            emit("error", error_type=capture["error"])
            return
        if "features" in capture:
            current = (txn.card_id, txn.occurred_at, txn.merchant, txn.category,
                       txn.merch_lat, txn.merch_long, txn.card.home_lat, txn.card.home_long)
            features = capture["features"]
            if (capture["event"] != current or txn.occurred_at.hour != features["hour"]
                    or not math.isclose(amount, features["amt"], abs_tol=1e-7, rel_tol=1e-7)):
                emit("input_mismatch")
                return
            context = capture["context"]
        else:
            features = advanced_features(**event, context=context, amount_usd=amount)
        # Retain the guard for edits and time-zone differences.
        if any(not math.isclose(features[k], v, abs_tol=1e-7, rel_tol=1e-7)
               for k, v in baseline["inputs"].items()):
            emit("input_mismatch")
            return
        ready = time.perf_counter()
        scores = predict_advanced([features], shared_iso=capture.get("iso")).iloc[0]
        finished = time.perf_counter()
        raw, platt = float(scores.raw), float(scores.platt)
        if not (0 <= raw <= 1 and 0 <= platt <= 1):
            raise ValueError("Invalid prediction")
        flagged = raw >= RAW_THRESHOLD
        explanation = {}
        if flagged:
            try:
                from .advanced_service import advanced_reasons
                reasons = advanced_reasons(features, scores, context)
                # Keep wording, amounts and behavioral details out of telemetry.
                explanation["factors"] = [r["factor"] for r in reasons]
            except Exception as exc:
                explanation["explanation_error"] = type(exc).__name__
            explanation["explanation_ms"] = (time.perf_counter()-finished)*1000
        evidence_start = time.perf_counter()
        try:
            from .personal_evidence import personal_evidence
            evidence = personal_evidence(txn.card, txn.occurred_at, features, context["count"])
        except Exception:
            evidence = {"status": "error"}
        personal_ms = (time.perf_counter()-evidence_start)*1000
        drift_status = "disabled"
        if getattr(settings, "ADVANCED_DRIFT_ENABLED", False):
            try:
                from .drift import observe
                population = "simulated" if txn.source == Transaction.Source.SIMULATED else "other"
                drift_status = observe(features, scores, txn.is_fraud_label, population)
            except Exception:
                drift_status = "error"
        emit("ok", drift_status=drift_status, **explanation, personal_status=evidence["status"], personal_unusual=evidence.get("unusual"),
             personal_ms=personal_ms, baseline_global=baseline["global"], baseline_final=baseline["final"],
             baseline_flag=baseline["flag"], baseline_threshold=baseline["threshold"],
             baseline_ms=baseline["ms"], raw=raw, platt=platt, candidate_flag=flagged,
             candidate_threshold=RAW_THRESHOLD, raw_delta=raw-baseline["global"],
             disagreement=flagged != baseline["flag"],
             global_disagreement=flagged != (baseline["global"] >= baseline["threshold"]),
             fx_fallback=fx.get("source") == "fallback",
             queue_ms=(started-submitted)*1000, feature_ms=(ready-started)*1000,
             inference_ms=(finished-ready)*1000, candidate_ms=(finished-started)*1000,
             label=txn.is_fraud_label if txn.source == Transaction.Source.SIMULATED else None)
    except Exception as exc:
        emit("error", error_type=type(exc).__name__)
    finally:
        connections.close_all()


def _submit(pk, baseline):
    if not _slots.acquire(blocking=False):
        emit("queue_full")
        logger.warning("Advanced shadow queue full, comparison skipped")
        return
    try:
        future = _pool.submit(_evaluate, pk, baseline, time.perf_counter())
    except Exception:
        _slots.release()
        raise
    future.add_done_callback(lambda _: _slots.release())


def schedule(txn, result, latency_ms, capture=None):
    if not enabled():
        return
    try:
        pk = txn.pk
        baseline = {"capture": capture, "inputs": dict(result["features"]), "global": float(result["global_score"]),
                    "final": float(result["score"]), "flag": bool(result["flagged"]),
                    "threshold": float(result["threshold"]), "ms": float(latency_ms)}
        transaction.on_commit(lambda: _submit(pk, baseline), robust=True)
    except Exception as exc:
        logger.warning("Advanced shadow scheduling failed: %s", type(exc).__name__)
