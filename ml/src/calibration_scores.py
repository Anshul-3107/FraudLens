"""Cache global scores only. No model fitting."""
import hashlib

import joblib
import pandas as pd

from advanced_ablation import ROOT
from advanced_features import NAMES, build
from config import ARTIFACTS, FEATURES_PARQUET, PROCESSED
from train import IF_FEATURES, XGB_ISO_FEATURES

CACHE = PROCESSED / "calibration_scores.parquet"
MODEL = ROOT / "combined.joblib"
ISO = ARTIFACTS / "isolation_forest.joblib"


def fingerprint():
    return hashlib.sha256(MODEL.read_bytes() + ISO.read_bytes()).hexdigest()


def main():
    cols = ["cc_num", "merchant", "category", "trans_date_trans_time", "split", "is_fraud"]
    raw = pd.read_parquet(FEATURES_PARQUET, columns=cols + XGB_ISO_FEATURES[:-1])
    raw = raw.sort_values(["cc_num", "trans_date_trans_time"]).reset_index(drop=True)
    mask = raw.split.eq("test")
    sample = raw.loc[mask].copy()
    sample[NAMES] = build(raw).loc[mask]
    sample["iso_score"] = -joblib.load(ISO).score_samples(sample[IF_FEATURES])
    model = joblib.load(MODEL)
    sample["score"] = model.predict_proba(sample[model.feature_names_in_])[:, 1].astype(float)
    output = sample[["trans_date_trans_time", "amt", "is_fraud", "score"]].copy()
    output.attrs["model_digest"] = fingerprint()
    output.to_parquet(CACHE, index=False)
    print(len(output), "rows saved to", CACHE)


if __name__ == "__main__":
    main()
