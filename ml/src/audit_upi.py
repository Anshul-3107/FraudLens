"""Profile a local UPI CSV without downloading data or training a model."""
import re

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from config import RAW


def profile(data):
    df = data.copy()
    df.columns = [re.sub(r"[^a-z0-9]+", "_", c.lower()).strip("_") for c in df]
    required = {"transaction_id", "timestamp", "amount_inr", "transaction_type",
                "merchant_category", "transaction_status", "fraud_flag"}
    missing = required.difference(df.columns)
    if missing or df.columns.has_duplicates or df.empty:
        raise ValueError(f"Check CSV headers and rows. Missing fields: {sorted(missing)}")
    ts = pd.to_datetime(df.timestamp, errors="coerce", format="mixed")
    amount = pd.to_numeric(df.amount_inr, errors="coerce")
    flags = pd.to_numeric(df.fraud_flag, errors="coerce")
    bad = {
        "missing ID": df.transaction_id.fillna("").astype(str).str.strip().eq(""),
        "duplicate ID": df.transaction_id.duplicated(keep=False),
        "invalid timestamp": ts.isna(),
        "invalid INR": ~np.isfinite(amount) | (amount <= 0),
        "invalid flag": ~flags.isin([0, 1]),
    }
    print("Rows:", len(df), "Date range:", ts.min(), ts.max())
    print("Quality issues:", {k: int(v.sum()) for k, v in bad.items()})
    print("Missing values:", df.isna().sum().loc[lambda s: s > 0].to_dict())
    ids = sorted(set(df.columns) & {"sender_id", "sender_account_id", "account_id", "user_id", "payer_id"})
    print("Possible account keys (verify stability):", ids)
    if any(v.any() for v in bad.values()):
        raise ValueError("Resolve quality issues before comparing distributions")
    print("Synthetic flags (unverified):", int(flags.sum()), f"({flags.mean():.3%})")
    df = df.assign(inr=amount, flagged=flags)
    for field, derived in {"hour_of_day": ts.dt.hour, "day_of_week": ts.dt.day_name(),
                           "is_weekend": ts.dt.dayofweek >= 5}.items():
        if field in df:
            print(field, "timestamp mismatches", df[field].ne(derived).fillna(True).sum())
    print(pd.crosstab(df.transaction_type, df.merchant_category).to_string())
    success = df.loc[df.transaction_status.eq("SUCCESS")]
    if not success.empty:
        # Raw numeric comparison only. This is not an FX conversion or fraud estimate.
        from config import FEATURES_PARQUET
        if FEATURES_PARQUET.exists():
            from train import VAL_START
            fit = pd.read_parquet(FEATURES_PARQUET, columns=["amt"],
                                  filters=[("split", "==", "train"),
                                           ("trans_date_trans_time", "<", VAL_START)])
            cutoff = fit.amt.quantile(.99)
            print(f"Successful raw INR above fit p99 ({cutoff:.2f}): {success.inr.gt(cutoff).mean():.2%}")
        if success.flagged.nunique() == 2:
            print("Successful amount-only flag ROC-AUC:",
                  round(roc_auc_score(success.flagged, success.inr), 4))
    for key in ("transaction_type", "transaction_status", "merchant_category"):
        groups = df.groupby(key, dropna=False)
        print(groups.agg(rows=("inr", "size"), median_INR=("inr", "median"),
                         flag_fraction=("flagged", "mean")).assign(
                             p95_INR=groups.inr.quantile(.95)).to_string())


if __name__ == "__main__":
    profile(pd.read_csv(RAW / "upi_transactions_2024.csv"))
