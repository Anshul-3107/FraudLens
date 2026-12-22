"""Offline currency comparison. Only the explicit train command fits models."""
import argparse
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score

from config import ARTIFACTS, FEATURES_PARQUET, RAW
from features import FEATURES
from train import SEED, VAL_START, train_xgb
from tune_threshold import REVIEW_COST, cost_threshold, outcome

ROOT = ARTIFACTS / "currency_experiment"
ABSOLUTE = {"amt", "log_amt"}
RELATIVE = {"amt_zscore", "amt_ratio_to_mean"}
COLD = dict(amt_zscore=0., amt_ratio_to_mean=1., secs_since_last=2592000.,
            txn_count_1h=0, txn_count_24h=0, is_new_merchant=1, is_new_category=1)


def normalize(amounts, units_per_usd):
    amounts = np.asarray(amounts, dtype=float)
    rates = np.asarray(units_per_usd, dtype=float)
    if rates.ndim and rates.shape != amounts.shape:
        raise ValueError("Provide one rate per transaction or a scalar")
    if any(not np.isfinite(a).all() or (a <= 0).any() for a in (amounts, rates)):
        raise ValueError("Amounts and units per USD must be positive and finite")
    return amounts / rates


def inputs(frame, variant, units_per_usd=1., cold=False):
    # History columns in the card snapshot were computed in USD. For a new
    # history, normalize each event first, before computing rolling statistics.
    exclude = {"original": set(), "A": RELATIVE, "B": ABSOLUTE, "C": set()}[variant]
    x = frame[[f for f in FEATURES if f not in exclude]].copy()
    if variant != "B":
        x["amt"] = normalize(frame.amt, 1. if variant == "original" else units_per_usd)
        x["log_amt"] = np.log1p(x.amt)
    if cold:
        for key, value in COLD.items():
            if key in x:
                x[key] = value
    return x


def read_split(split):
    return pd.read_parquet(FEATURES_PARQUET, columns=FEATURES + ["trans_date_trans_time", "is_fraud"],
                           filters=[("split", "==", split)])


def add_iso(x, iso):
    x["iso_score"] = -iso.score_samples(x[iso.feature_names_in_])
    return x


def train(variant):
    folder = ROOT / variant
    raw = read_split("train")
    mask = raw.trans_date_trans_time < VAL_START
    fit = inputs(raw.loc[mask], variant)
    val = inputs(raw.loc[~mask], variant)
    iso = IsolationForest(n_estimators=200, max_samples=256, random_state=SEED, n_jobs=-1)
    iso.fit(fit.drop(columns="category_code"))
    add_iso(fit, iso)
    add_iso(val, iso)
    cols = list(fit)
    fit["is_fraud"] = raw.is_fraud
    val["is_fraud"] = raw.is_fraud
    model = train_xgb(fit, val, cols)
    val["score"] = model.predict_proba(val[cols])[:, 1]
    # Monetary loss is always evaluated in the original reference units.
    val["amt"] = raw.amt
    threshold = cost_threshold(val, REVIEW_COST)
    meta = dict(variant=variant, threshold=threshold, review_cost=REVIEW_COST,
                features=cols, validation_ap=average_precision_score(val.is_fraud, val.score))
    folder.mkdir(parents=True, exist_ok=True)
    joblib.dump(iso, folder / "isolation_forest.joblib")
    joblib.dump(model, folder / "xgb_with_iso.joblib")
    (folder / "threshold.json").write_text(json.dumps(meta, indent=2))
    print(variant, meta)


def load(variant):
    folder = ROOT / variant if variant in ("A", "B") else ARTIFACTS
    return (joblib.load(folder / "isolation_forest.joblib"),
            joblib.load(folder / "xgb_with_iso.joblib"),
            json.loads((folder / "threshold.json").read_text())["threshold"])


def score(bundle, x):
    iso, model, _ = bundle
    return model.predict_proba(add_iso(x, iso)[model.feature_names_in_])[:, 1]


def benchmark(rate):
    test = read_split("test")
    scaled = test.copy()
    scaled["amt"] = test.amt * rate
    upi = pd.read_csv(RAW / "upi_transactions_2024.csv")
    amounts = upi.loc[upi.transaction_status == "SUCCESS", "amount (INR)"].to_numpy()
    # Only substitute the amount distribution. No synthetic flags or invented account keys.
    proxy = test.sample(n=len(amounts), replace=True, random_state=SEED).reset_index(drop=True)
    proxy["amt"] = amounts
    proxy["dist_home_merchant_km"] = 76.
    rows, stress = [], []
    for variant in ("original", "A", "B", "C"):
        bundle = load(variant)
        threshold = bundle[2]
        for name, frame, units, cold in [("USD", test, 1., False),
                                         ("scaled", scaled, rate, False),
                                         ("cold", test, 1., True)]:
            pred = score(bundle, inputs(frame, variant, units, cold))
            result = test[["amt", "is_fraud"]].assign(score=pred)
            rows.append(dict(variant=variant, scenario=name, units_per_usd=units,
                             ap=average_precision_score(test.is_fraud, pred),
                             **outcome(result, threshold, REVIEW_COST)))
        flags = score(bundle, inputs(proxy, variant, rate, cold=True)) >= threshold
        stress.append(dict(variant=variant, units_per_usd=rate, rows=len(flags),
                           proxy_alert_fraction=flags.mean()))
        print("Evaluated", variant, flush=True)
    ROOT.mkdir(exist_ok=True)
    for name, results in [("card_metrics", rows), ("upi_amount_stress", stress)]:
        table = pd.DataFrame(results)
        table.to_csv(ROOT / (name + ".csv"), index=False)
        print(table.round(5).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["train", "benchmark"])
    parser.add_argument("--variant", choices=["A", "B", "both"], default="both")
    parser.add_argument("--rate", type=float, default=85., help="Illustrative INR per USD")
    args = parser.parse_args()
    if args.command == "train":
        for key in ("AB" if args.variant == "both" else args.variant):
            print("Training", key, flush=True)
            train(key)
    else:
        benchmark(args.rate)
