"""Read-only evaluation of the advanced global model. No alert or profile writes."""
import hashlib
from io import BytesIO
from .artifact_release import verified, load_spec
from datetime import timezone
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from scipy.special import expit, logit

from .personal_evidence import personal_evidence
from .ml_service import _load_module, compute_features, get_bundle


RAW_THRESHOLD = 0.16


@lru_cache(maxsize=2)
def _bundle(root):
    folder = root / "advanced_experiment"
    model_path = folder / "combined.joblib"
    iso_path = root / "isolation_forest.joblib"
    spec = load_spec(folder / "calibration/calibrators.json", "advanced_experiment/calibration/calibrators.json")
    model_data = verified(model_path, "advanced_experiment/combined.joblib")
    iso_data = verified(iso_path, "isolation_forest.joblib")
    digest = hashlib.sha256(model_data)
    digest.update(iso_data)
    if digest.hexdigest() != spec["model_digest"]:
        raise ValueError("Calibration model mismatch")
    model = joblib.load(BytesIO(model_data))
    model.set_params(n_jobs=1)
    bundle = get_bundle()
    iso = bundle.iso if bundle.iso is not None else joblib.load(BytesIO(iso_data))
    base = bundle.features.FEATURES
    extra = _load_module("fraudlens_advanced_features", "advanced_features.py")
    if list(model.feature_names_in_) != base + ["iso_score"] + extra.NAMES:
        raise ValueError("Advanced model schema mismatch")
    if list(iso.feature_names_in_) != [key for key in base if key != "category_code"]:
        raise ValueError("Isolation Forest schema mismatch")
    slope, intercept = spec["specs"]["platt"]["weights"]
    if not np.isfinite([slope, intercept]).all() or slope <= 0:
        raise ValueError("Invalid calibration weights")
    return iso, model, slope, intercept


def advanced_features(*, card, occurred_at, amount_usd, merchant, category,
                      merch_lat=None, merch_long=None, context=None):
    """Current amount must already be USD. Prior amounts use stored FX snapshots."""
    if occurred_at.utcoffset() is None or not np.isfinite(float(amount_usd)) or float(amount_usd) <= 0:
        raise ValueError("Expected an aware timestamp and a positive finite USD amount")
    return compute_features(card=card, occurred_at=occurred_at.astimezone(timezone.utc),
                            merchant=merchant, category=category, amount=amount_usd,
                            merch_lat=merch_lat, merch_long=merch_long, advanced=True, explanation_context=context)


def predict_advanced(rows, *, shared_iso=None):
    """Score one or more feature dictionaries without applying a decision threshold."""
    iso, model, slope, intercept = _bundle(Path(settings.ML_ARTIFACTS_DIR))
    frame = pd.DataFrame(rows)
    if set(frame) != set(model.feature_names_in_) - {"iso_score"} or not np.isfinite(frame.to_numpy()).all():
        raise ValueError("Expected 23 finite model inputs")
    if shared_iso is None:
        frame["iso_score"] = -iso.score_samples(frame[iso.feature_names_in_])
    elif len(frame) == 1 and np.isfinite(shared_iso):
        frame["iso_score"] = shared_iso
    else:
        raise ValueError("Expected a single finite shared Isolation Forest score")
    raw = model.predict_proba(frame[model.feature_names_in_])[:, 1].astype(float)
    return pd.DataFrame(dict(iso_score=frame.iso_score, raw=raw,
                             platt=expit(slope * logit(np.clip(raw, 1e-12, 1-1e-12)) + intercept)))


def advanced_reasons(features, scores, context):
    from .advanced_explain import explain
    _, model, _, _ = _bundle(Path(settings.ML_ARTIFACTS_DIR))
    return explain(model, dict(features, iso_score=float(scores["iso_score"])), context)


def score_advanced(**event):
    context = {}
    features = advanced_features(**event, context=context)
    scores = predict_advanced([features]).iloc[0].to_dict()
    return {"features": features, **scores, "fraud_probability": scores["platt"],
            "flagged": scores["raw"] >= RAW_THRESHOLD,
            "reasons": advanced_reasons(features, scores, context),
            "personal_evidence": personal_evidence(event["card"], event["occurred_at"], features, context["count"])}
