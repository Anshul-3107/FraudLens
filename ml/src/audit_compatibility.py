"""Read-only audit of the local feature snapshot and global scoring artifacts."""
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from config import ARTIFACTS, FEATURES_PARQUET
from features import FEATURES, CATEGORIES
from train import VAL_START


def main():
    cols = ["trans_num", "cc_num", "split", "trans_date_trans_time", "is_fraud"]
    df = pd.read_parquet(FEATURES_PARQUET, columns=cols + FEATURES)
    ts = df.trans_date_trans_time
    train = df.split.eq("train")
    test = df.split.eq("test")
    if not (train | test).all() or df[cols].isna().any().any():
        raise ValueError("Invalid split or missing identifiers, timestamps or labels")
    if not df.is_fraud.isin([0, 1]).all() or not np.isfinite(df[FEATURES]).all().all():
        raise ValueError("Invalid labels or non-finite features")
    if not df.category_code.isin(range(len(CATEGORIES))).all() or (df.amt <= 0).any():
        raise ValueError("Invalid category or amount")
    print("Duplicate transaction IDs", df.trans_num.duplicated().sum())
    print("Strict time separation", ts[train].max() < ts[test].min())
    for name, mask in [("fit", train & (ts < VAL_START)), ("validation", train & (ts >= VAL_START)), ("test", test)]:
        part = df.loc[mask]
        print(name, len(part), "frauds", part.is_fraud.sum(), "cards", part.cc_num.nunique(),
              "dates", ts[mask].min(), ts[mask].max(),
              "amount p50/p95/p99", part.amt.quantile([.5, .95, .99]).tolist())
    print("Test cards absent from train", len(set(df.cc_num[test]) - set(df.cc_num[train])))
    x = df.loc[test, FEATURES].copy()
    y = df.is_fraud[test].eq(1)
    iso = joblib.load(ARTIFACTS / "isolation_forest.joblib")
    model = joblib.load(ARTIFACTS / "xgb_with_iso.joblib")
    threshold = json.loads((ARTIFACTS / "threshold.json").read_text())["threshold"]
    print("Global threshold", threshold)
    for name in ["baseline", "amount x85", "distance 76", "neutral history"]:
        row = x.copy()
        if name == "amount x85":
            # Isolate raw amount sensitivity, keeping relative features fixed.
            row["amt"] = x.amt * 85
            row["log_amt"] = np.log1p(row.amt)
        elif name == "distance 76":
            row["dist_home_merchant_km"] = 76.0
        elif name == "neutral history":
            for key, value in dict(amt_zscore=0, amt_ratio_to_mean=1, secs_since_last=2592000,
                                   txn_count_1h=0, txn_count_24h=0, is_new_merchant=1, is_new_category=1).items():
                row[key] = value
        row["iso_score"] = -iso.score_samples(row[iso.feature_names_in_])
        score = model.predict_proba(row[model.feature_names_in_])[:, 1]
        alert = score >= threshold
        tp = (alert & y).sum()
        print(name, "alerts", alert.sum(), "FP", (alert & ~y).sum(), "FN", (~alert & y).sum(),
              "precision %.4f recall %.4f AP %.4f ROC %.4f" %
              (tp / max(1, alert.sum()), tp / y.sum(), average_precision_score(y, score), roc_auc_score(y, score)))


if __name__ == "__main__":
    main()
