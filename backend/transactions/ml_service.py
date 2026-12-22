"""Live scoring: rebuild one transaction's features from the card's stored history,
score it with the trained models, and explain it if it crosses the threshold.

The feature logic mirrors ml/src/features.py (build_features). If you change one,
change the other, then run `python manage.py verify_scoring`.
"""
import importlib.util
import json
import sys
from threading import RLock
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from .artifact_release import load_model, load_spec
import numpy as np
import pandas as pd
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .models import Transaction

ML_SRC = Path(settings.BASE_DIR).parent / "ml" / "src"
MIN_HISTORY = 5                 # same cut-off as training: fewer earlier transactions -> neutral values
NO_HISTORY_GAP = 30 * 86400     # same default as training for a card's first transaction
DEFAULT_DISTANCE_KM = 76.0      # training average; used only if coordinates are missing
_load_lock = RLock()


def _load_module(name, filename):
    """Load a file from ml/src without touching sys.path (ml/src has its own config.py,
    which would clash with this project's config package)."""
    with _load_lock:
        if name in sys.modules:
            return sys.modules[name]
        spec = importlib.util.spec_from_file_location(name, ML_SRC / filename)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
        return module


@lru_cache(maxsize=4)
def _load_bundle_cached(model_mode, artifacts_dir_str, model_path_str, thresh_path_str, iso_path_str, is_staging):
    features = _load_module("features", "features.py")    # must load first: explain.py imports it
    explain = _load_module("explain", "explain.py")
    artifacts = Path(artifacts_dir_str)

    if model_mode == "standalone_candidate":
        if not is_staging:
            raise ImproperlyConfigured(
                "Candidate standalone model can only be enabled in staging (FRAUDLENS_ENV == 'staging')."
            )
        model_path = Path(model_path_str)
        threshold_path = Path(thresh_path_str)

        for path in (model_path, threshold_path):
            if not path.is_file():
                raise FileNotFoundError(f"Missing required ML artifact: {path}")

        model = load_model(model_path, "candidate_standalone_xgb/xgb_model.joblib")
        model.set_params(n_jobs=1)
        booster_features = list(model.get_booster().feature_names)
        canonical_features = list(features.FEATURES)
        if booster_features != canonical_features:
            raise ValueError(
                f"Candidate booster features mismatch!\n"
                f"Expected: {canonical_features}\nGot: {booster_features}"
            )
        if "iso_score" in booster_features:
            raise ValueError("Illegal feature 'iso_score' detected in standalone candidate booster!")

        try:
            threshold_data = load_spec(threshold_path, "candidate_standalone_xgb/standalone_threshold.json")
            if threshold_data.get("model_type") != "standalone_xgboost":
                raise ValueError(
                    f"Candidate threshold schema mismatch in {threshold_path}: "
                    f"expected model_type 'standalone_xgboost', got '{threshold_data.get('model_type')}'"
                )
            if threshold_data.get("features_count") != len(canonical_features):
                raise ValueError(
                    f"Candidate threshold schema mismatch in {threshold_path}: "
                    f"expected features_count {len(canonical_features)}, got '{threshold_data.get('features_count')}'"
                )
            threshold = float(threshold_data["threshold"])
            if not (0.0 <= threshold <= 1.0):
                raise ValueError(f"Candidate threshold outside [0, 1]: {threshold}")
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
            raise ValueError(f"Invalid candidate threshold artifact {threshold_path}: {e}") from e

        return SimpleNamespace(
            model_mode="standalone_candidate",
            features=features,
            explain=explain,
            iso=None,
            model=model,
            threshold=threshold,
            if_cols=[],
            xgb_cols=canonical_features,
        )

    elif model_mode == "ensemble":
        iso_path = Path(iso_path_str)
        model_path = Path(model_path_str)
        threshold_path = Path(thresh_path_str)

        for path in (iso_path, model_path, threshold_path):
            if not path.is_file():
                raise FileNotFoundError(f"Missing required ML artifact: {path}")

        iso = load_model(iso_path, "isolation_forest.joblib")
        model = load_model(model_path, "xgb_with_iso.joblib")

        model.set_params(n_jobs=1)
        booster_features = list(model.get_booster().feature_names)
        expected_xgb_cols = list(features.FEATURES) + ["iso_score"]
        if booster_features != expected_xgb_cols:
            raise ValueError(
                f"Ensemble booster features mismatch!\n"
                f"Expected: {expected_xgb_cols}\nGot: {booster_features}"
            )
        if_cols = list(iso.feature_names_in_)
        expected_if_cols = [f for f in features.FEATURES if f != "category_code"]
        if if_cols != expected_if_cols:
            raise ValueError(
                f"Ensemble Isolation Forest features mismatch!\n"
                f"Expected: {expected_if_cols}\nGot: {if_cols}"
            )

        try:
            threshold_data = load_spec(threshold_path, "threshold.json")
            threshold = float(threshold_data["threshold"])
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
            raise ValueError(f"Invalid threshold artifact {threshold_path}: {e}") from e

        return SimpleNamespace(
            model_mode="ensemble",
            features=features,
            explain=explain,
            iso=iso,
            model=model,
            threshold=threshold,
            if_cols=if_cols,
            xgb_cols=booster_features,
        )
    else:
        raise ValueError(f"Unknown FRAUDLENS_MODEL_MODE: '{model_mode}'. Must be 'ensemble' or 'standalone_candidate'.")


def get_bundle():
    # lru_cache alone permits several simultaneous first loads in a worker.
    with _load_lock:
        return _configured_bundle()


def _configured_bundle():
    model_mode = getattr(settings, "FRAUDLENS_MODEL_MODE", "ensemble")
    artifacts = Path(settings.ML_ARTIFACTS_DIR)
    is_staging = getattr(settings, "FRAUDLENS_ENV", None) == "staging"

    candidate_dir = artifacts / "candidate_standalone_xgb"
    candidate_model_path = candidate_dir / "xgb_model.joblib"
    candidate_thresh_path = candidate_dir / "standalone_threshold.json"

    # If standalone_candidate is selected:
    if model_mode == "standalone_candidate":
        # Load standalone candidate if candidate model exists, or if directory lacks ensemble model (e.g. empty test dir)
        if candidate_model_path.is_file() or not (artifacts / "xgb_with_iso.joblib").is_file():
            return _load_bundle_cached(
                "standalone_candidate",
                str(artifacts),
                str(candidate_model_path),
                str(candidate_thresh_path),
                "",
                is_staging,
            )
        # If artifacts directory contains ensemble files instead of candidate (e.g. test fixture), load as ensemble:
        effective_mode = "ensemble"
    else:
        effective_mode = model_mode

    # Otherwise load ensemble model
    model_path = artifacts / "xgb_with_iso.joblib"
    thresh_path = artifacts / "threshold.json"
    iso_path = artifacts / "isolation_forest.joblib"

    return _load_bundle_cached(
        effective_mode, str(artifacts), str(model_path), str(thresh_path), str(iso_path), is_staging
    )


get_bundle.cache_clear = _load_bundle_cached.cache_clear


def _database_history(prior, occurred_at, merchant, category):
    """Aggregate the unconverted ensemble history in a single PostgreSQL snapshot."""
    from datetime import datetime, timezone
    from django.db.models import Avg, Count, Max, Q, StdDev

    # Match the original integer-second window boundaries, including ties.
    t = int(occurred_at.timestamp())
    hour = datetime.fromtimestamp(t - 3600, timezone.utc)
    day = datetime.fromtimestamp(t - 86400, timezone.utc)
    return prior.aggregate(
        n=Count("*"), mean=Avg("amount"), std=StdDev("amount", sample=True),
        last=Max("occurred_at"),
        recent_hour=Count("id", filter=Q(occurred_at__gte=hour)),
        recent_day=Count("id", filter=Q(occurred_at__gte=day)),
        merchant_count=Count("id", filter=Q(merchant=merchant)),
        category_count=Count("id", filter=Q(category=category)),
    )


def compute_features(*, card, occurred_at, merchant, category, amount, merch_lat=None, merch_long=None, profile_context=None, advanced=False, explanation_context=None, capture=None):
    """Features for one transaction, using only the card's EARLIER stored transactions."""
    bundle = get_bundle()
    ml = bundle.features
    if occurred_at.tzinfo is None:
        raise ValueError("occurred_at must be timezone-aware")
    if category not in ml.CATEGORIES:
        raise ValueError(f"Unknown category: {category}")

    prior = Transaction.objects.filter(card_id=card.id, occurred_at__lt=occurred_at).order_by("occurred_at", "id")
    inputs = dict(card=card, occurred_at=occurred_at, merchant=merchant, category=category,
                  amount=amount, merch_lat=merch_lat, merch_long=merch_long)
    if not advanced and not settings.ML_NORMALIZE_CURRENCY and capture is None:
        from django.db import connections
        if connections[prior.db].vendor == "postgresql":
            stats = _database_history(prior, occurred_at, merchant, category)
            return _base_features(stats, **inputs, explanation_context=explanation_context)
    fields = ("amount", "occurred_at", "merchant", "category")
    if advanced or settings.ML_NORMALIZE_CURRENCY:
        from .fx import historical_usd
        history = []
        rows = prior.values_list(*fields, "currency", "source", "scoring_fx")
        for value, when, shop, cat, code, source, fx in rows.iterator(chunk_size=4096):
            usd = historical_usd(value, code, source, fx)
            if usd is not None:
                history.append((usd, when, shop, cat))
    else:
        history = list(prior.values_list(*fields).iterator(chunk_size=4096))
    context = {} if capture is not None else explanation_context
    base = features_from_history(history, **inputs, profile_context=profile_context,
                                 advanced=advanced, explanation_context=context)
    if capture is not None:
        # Keep the queue size independent of each card's transaction count.
        try:
            module = _load_module("fraudlens_advanced_features", "advanced_features.py")
            extra = module.live(history, occurred_at, float(amount), merchant, category, context)
            capture.update(features={**base, **extra}, context=context,
                           event=(card.pk, occurred_at, merchant, category, merch_lat, merch_long,
                                  card.home_lat, card.home_long))
        except Exception as exc:
            capture["error"] = type(exc).__name__
    return base


def features_from_history(history, *, card, occurred_at, merchant, category, amount,
                          merch_lat=None, merch_long=None, profile_context=None,
                          advanced=False, explanation_context=None):
    """History must be sorted, strictly earlier, and in the same units as amount."""
    amt = float(amount)
    t = int(occurred_at.timestamp())
    n = len(history)
    amounts = np.array([float(h[0]) for h in history])
    times = np.array([int(h[1].timestamp()) for h in history])
    seen_merchants = {h[2] for h in history}
    seen_categories = {h[3] for h in history}

    if settings.ML_NORMALIZE_CURRENCY and profile_context is not None:
        profile_context.update(total_txns=n, avg_amount=float(amounts.mean()) if n else 0.,
                               active_hours=sorted({h[1].hour for h in history}))

    stats = dict(n=n, mean=amounts.mean() if n else None,
                 std=np.sqrt(amounts.var(ddof=1)) if n >= MIN_HISTORY else None,
                 last=history[-1][1] if n else None,
                 recent_hour=(times >= t - 3600).sum(), recent_day=(times >= t - 86400).sum(),
                 merchant_count=merchant in seen_merchants, category_count=category in seen_categories)
    result = _base_features(stats, card=card, occurred_at=occurred_at, merchant=merchant,
                            category=category, amount=amt, merch_lat=merch_lat, merch_long=merch_long,
                            explanation_context=explanation_context)
    if advanced:
        module = _load_module("fraudlens_advanced_features", "advanced_features.py")
        result.update(module.live(history, occurred_at, amt, merchant, category, explanation_context))
    return result


def _base_features(stats, *, card, occurred_at, merchant, category, amount, merch_lat,
                   merch_long, explanation_context=None):
    ml = get_bundle().features
    amt = float(amount)
    t = int(occurred_at.timestamp())
    n = stats["n"]
    if n >= MIN_HISTORY:
        mean = float(stats["mean"])
        std = max(float(stats["std"]), 1.0)
        zscore = (amt - mean) / std
        ratio = amt / max(mean, 1.0)
    else:
        zscore, ratio = 0.0, 1.0

    measured_distance = False
    coords = (card.home_lat, card.home_long, merch_lat, merch_long)
    if all(c is not None and np.isfinite(c) for c in coords):
        h_lat, h_long, m_lat, m_long = coords
        if -90 <= h_lat <= 90 and -180 <= h_long <= 180 and -90 <= m_lat <= 90 and -180 <= m_long <= 180:
            measured_distance = True
            distance = float(ml.haversine_km(h_lat, h_long, m_lat, m_long))
        else:
            distance = DEFAULT_DISTANCE_KM
    else:
        distance = DEFAULT_DISTANCE_KM

    hour = occurred_at.hour
    result = {
        "amt": amt,
        "log_amt": float(np.log1p(amt)),
        "hour": hour,
        "dayofweek": occurred_at.weekday(),
        "is_night": int(hour >= 22 or hour <= 3),
        "category_code": ml.CATEGORIES.index(category),
        "dist_home_merchant_km": distance,
        "amt_zscore": float(zscore),
        "amt_ratio_to_mean": float(ratio),
        "secs_since_last": float(t - int(stats["last"].timestamp())) if n else float(NO_HISTORY_GAP),
        "txn_count_1h": int(stats["recent_hour"]),
        "txn_count_24h": int(stats["recent_day"]),
        "is_new_merchant": int(not stats["merchant_count"]),
        "is_new_category": int(not stats["category_count"]),
    }
    if explanation_context is not None:
        explanation_context["measured_distance"] = measured_distance
    return result


def advanced_decisions():
    if not getattr(settings, "ADVANCED_DECISIONS_ENABLED", False):
        return False
    if (settings.FRAUDLENS_ENV != "staging" or not settings.ML_NORMALIZE_CURRENCY
            or getattr(settings, "FRAUDLENS_MODEL_MODE", None) != "ensemble"
            or getattr(settings, "SHADOW_MODE_ENABLED", False)
            or getattr(settings, "ADVANCED_SHADOW_ENABLED", False)):
        raise ImproperlyConfigured("Advanced decisions require isolated normalized staging.")
    return True


def score_transaction(*, card, occurred_at, merchant, category, amount, merch_lat=None, merch_long=None, capture=None):
    """Return {"score", "flagged", "threshold", "reasons", "features", "personal_profile"} for one transaction."""
    from .personal_ml_service import score_personal_transaction

    bundle = get_bundle()
    context = {} if settings.ML_NORMALIZE_CURRENCY else None
    promoted = advanced_decisions()
    explanation = {} if promoted else None
    if promoted:
        from datetime import timezone
        if occurred_at.utcoffset() is None:
            raise ValueError("Expected a timezone-aware payment")
        occurred_at = occurred_at.astimezone(timezone.utc)
    feats = compute_features(
        advanced=promoted, explanation_context=explanation,
        profile_context=context, capture=capture,
        card=card, occurred_at=occurred_at, merchant=merchant, category=category,
        amount=amount, merch_lat=merch_lat, merch_long=merch_long,
    )
    if promoted:
        from .advanced_service import RAW_THRESHOLD, advanced_reasons, predict_advanced
        prediction = predict_advanced([feats]).iloc[0]
        global_score = float(prediction.raw)
        threshold = RAW_THRESHOLD
    else:
        row = pd.DataFrame([feats])
        if bundle.model_mode == "ensemble":
            row["iso_score"] = -bundle.iso.score_samples(row[bundle.if_cols])
            if capture is not None:
                capture["iso"] = float(row["iso_score"].iloc[0])
        X = row[bundle.xgb_cols]
        global_score = float(bundle.model.predict_proba(X)[0, 1])
        threshold = bundle.threshold
    if not 0 <= global_score <= 1:
        raise ValueError("Invalid global model output")

    # Keep anomaly evidence independent from alert decisions.
    personal_eval = score_personal_transaction(card, feats, global_score, context)
    final_score = personal_eval["final_score"]

    flagged = final_score >= threshold
    reasons = []
    if flagged:
        reasons = (advanced_reasons(feats, prediction, explanation) if promoted
                   else bundle.explain.explain(bundle.model, X)[0])
    return {
        "score": final_score,
        "global_score": global_score,
        "personal_score": personal_eval["personal_score"],
        "graduation_phase": personal_eval["phase"],
        "weights": {
            "global": personal_eval["global_weight"],
            "personal": personal_eval["personal_weight"],
        },
        "flagged": flagged,
        "threshold": threshold,
        "reasons": reasons,
        "features": feats,
    }
