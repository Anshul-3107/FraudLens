"""Compare saved global models on unseen cards and simulated new enrollments."""
import numpy as np
import pandas as pd

from config import FEATURES_PARQUET, TRAIN_CSV, TEST_CSV
from currency_experiment import ROOT, inputs, load, score
from features import build_features
from train import VAL_START


def enrollment(path, validation):
    cols = ["trans_date_trans_time", "cc_num", "unix_time", "merchant", "category",
            "amt", "dob", "gender", "city_pop", "lat", "long", "merch_lat", "merch_long", "is_fraud"]
    parts = []
    for chunk in pd.read_csv(path, usecols=cols, parse_dates=["trans_date_trans_time"], chunksize=100000):
        if validation:
            chunk = chunk[chunk.trans_date_trans_time >= VAL_START]
        parts.append(chunk.sort_values("unix_time", kind="stable").groupby("cc_num").head(16))
    rows = pd.concat(parts).sort_values("unix_time", kind="stable").groupby("cc_num").head(16)
    return build_features(rows)


def main():
    val = enrollment(TRAIN_CSV, True)
    test = enrollment(TEST_CSV, False)
    # Derive strictly prior counts even when the parquet lacks card_prior_count.
    keys = pd.read_parquet(FEATURES_PARQUET, columns=["cc_num", "trans_date_trans_time", "split"])
    prior = keys.groupby("cc_num").trans_date_trans_time.rank(method="min") - 1
    natural = pd.read_parquet(FEATURES_PARQUET, filters=[("split", "==", "test")])
    natural = natural.loc[prior[keys.split.eq("test")].to_numpy() < 16].copy()
    print("Unseen early test cards:", natural.cc_num.nunique())
    thresholds = {}
    for key in ("C", "A"):
        bundle = load(key)
        thresholds[key] = bundle[2]
        for df in (val, test, natural):
            df[key] = score(bundle, inputs(df, key))
    positives = val[val.is_fraud == 1]
    target = int((positives.C >= thresholds["C"]).sum())
    if not target:
        raise ValueError("No validation positives caught by C")
    thresholds["A_matched"] = float(positives.A.nlargest(target).min())
    thresholds["C_matched"] = float(positives.C.nlargest(target).min())
    for df in (test, val):
        df["switch"] = np.where(df.card_prior_count < 5, df.A >= thresholds["A_matched"],
                                 df.C >= thresholds["C"])
    rows = []
    for name, df in [("natural", natural), ("validation_reset", val), ("test_reset", test),
                     ("test_first", test[test.card_prior_count == 0]),
                     ("test_1_4", test[test.card_prior_count.between(1, 4)]),
                     ("test_5_15", test[test.card_prior_count >= 5])]:
        y = df.is_fraud.eq(1)
        policies = dict(thresholds)
        if "switch" in df:
            policies["switch"] = np.nan
        for policy, threshold in policies.items():
            alert = df["switch"] if policy == "switch" else df[policy[0]] >= threshold
            fp = int((alert & ~y).sum())
            rows.append(dict(sample=name, policy=policy, threshold=threshold, rows=len(df),
                             fraud=int(y.sum()), fp=fp, fn=int((~alert & y).sum()),
                             recall=alert[y].mean(), fpr=fp / (~y).sum() if (~y).any() else np.nan))
    report = pd.DataFrame(rows)
    print(report.round(5).to_string(index=False))
    report.to_csv(ROOT / "cold_start.csv", index=False)


if __name__ == "__main__":
    main()
