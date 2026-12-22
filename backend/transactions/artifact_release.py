"""Pins for reviewed global artifacts. Update together with each model release."""
import hashlib
from io import BytesIO
import json
from pathlib import Path

import joblib

RELEASE = "2026-12-22.1"
SHA256 = {
    "threshold.json": "90c65332a12c5b4c51f0adc6b07e914bb1e875931842cfdbf8344700e543e2db",
    "isolation_forest.joblib": "396fcee6c12d762d98e435aab185f2409616b95921d91990d539337a6093e769",
    "xgb_with_iso.joblib": "b470ce023dc546876ac246de3f912c716e7db763e2d83b57d25ace49a58dd2b8",
    "advanced_experiment/combined.joblib": "40dfb280f0b722ab3cfbe444b1f26c608b5e20d73a10f261b270014ceb7e9053",
    "advanced_experiment/calibration/calibrators.json": "dfffdc9ad634f8eb85fb36580a178030b44d93e15a564b299e035bdb54555ff6",
    "candidate_standalone_xgb/xgb_model.joblib": "44d991967a6e8290fb916f5f760b4e8241e4789426d3fe6947cd77158202d553",
    "candidate_standalone_xgb/standalone_threshold.json": "44d64f6fd7ab5d3ea20eeb24ef2744b96f3ae4c0ad84914833f32a3804229021",
}


def verified(path, name):
    data = Path(path).read_bytes()
    # Git may convert JSON line endings on Windows. Binary models stay exact.
    if name.endswith(".json"):
        data = data.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != SHA256[name]:
        kind = "threshold artifact" if "threshold" in name else "model artifact"
        raise ValueError(f"Invalid {kind} {name} for release {RELEASE}")
    return data


def load_model(path, name):
    return joblib.load(BytesIO(verified(path, name)))


def load_spec(path, name):
    return json.loads(verified(path, name))
