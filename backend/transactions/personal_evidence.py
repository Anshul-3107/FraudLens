"""Independent anomaly evidence. Never accepts or modifies the global probability."""
import math
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
from django.conf import settings

from .personal_ml_service import PERSONAL_IF_FEATURES

MIN_ROWS = 20
WINDOW = 100


def registered(card):
    return not (card.card_ref.startswith("unreg_") or "unregistered" in card.label.lower())


def artifact_path(card):
    return Path(settings.ML_PERSONAL_DIR) / "evidence_usd_v1" / f"card_{card.pk}.joblib"


@lru_cache(maxsize=8)
def _load(path, modified_ns):
    return joblib.load(path)


def personal_evidence(card, occurred_at, features, prior_count):
    """Use the forest's own outlier boundary. The returned score is not a probability."""
    if not registered(card):
        return {"status": "unregistered"}
    if prior_count < MIN_ROWS:
        return {"status": "insufficient_history"}
    try:
        path = artifact_path(card)
        if not path.is_file():
            return {"status": "missing"}
        saved = _load(path, path.stat().st_mtime_ns)
        if (saved["version"] != "usd_v1" or saved["card_id"] != card.pk
                or saved["card_created"] != card.created_at or saved["owner_id"] != card.owner_id
                or not MIN_ROWS <= saved["rows"] <= min(prior_count, WINDOW)):
            return {"status": "incompatible"}
        if saved["through"] >= occurred_at:
            return {"status": "future_history"}
        model = saved["model"]
        if list(model.feature_names_in_) != PERSONAL_IF_FEATURES:
            return {"status": "incompatible"}
        x = pd.DataFrame([{key: features[key] for key in PERSONAL_IF_FEATURES}])
        score = -float(model.score_samples(x)[0])
        boundary = -float(model.offset_)
        if not (math.isfinite(score) and math.isfinite(boundary) and 0 <= score <= 1 and 0 <= boundary <= 1):
            return {"status": "invalid"}
        return dict(status="available", anomaly_score=score, boundary=boundary, unusual=score > boundary)
    except Exception:
        return {"status": "error"}
