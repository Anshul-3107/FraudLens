"""Offline threshold comparisons using frozen global scores, never personal scores."""
import numpy as np
import pandas as pd

from audit_cold_start import enrollment
from config import FEATURES_PARQUET, TEST_CSV, TRAIN_CSV
from currency_experiment import ROOT, inputs, load, score
from features import FEATURES
from train import VAL_START
from tune_threshold import GRID, REVIEW_COST

BANDS = ["0", "1-4", "5-15", "16-50", "51-100", "101+"]


def summarize(df, threshold, review):
    actual = df.is_fraud.to_numpy() == 1
    alert = df.score.to_numpy() >= threshold
    missed = actual & ~alert
    loss = round(float(df.amt.to_numpy()[missed].sum()), 2)
    return dict(rows=len(df), fraud=int(actual.sum()), alerts=int(alert.sum()),
                fp=int((alert & ~actual).sum()), fn=int(missed.sum()),
                recall=float(alert[actual].mean()) if actual.any() else np.nan,
                missed_usd=loss, cost_usd=round(loss + review * int(alert.sum()), 2))


def best(df, review):
    # Integer cents avoid comparing nearly equal floating-point losses.
    pos = np.argsort(df.score.to_numpy())
    scores = df.score.to_numpy()[pos].astype(float)
    missed = np.rint(df.amt.to_numpy()[pos] * 100) * df.is_fraud.to_numpy()[pos]
    cuts = np.searchsorted(scores, GRID, side="left")
    costs = np.r_[0, missed.cumsum()][cuts] + (len(df) - cuts) * review * 100
    return float(GRID[costs.argmin()])


def policies(val, default, review):
    pooled = best(val, review)
    adaptive = {}
    for name, part in val.groupby("band", observed=True):
        # Avoid choosing thresholds on single-class or tiny validation groups.
        count = part.is_fraud.sum()
        adaptive[name] = best(part, review) if min(count, len(part)-count) >= 20 else pooled
    return {"current": dict.fromkeys(BANDS, default), "pooled": dict.fromkeys(BANDS, pooled),
            "adaptive": {name: adaptive.get(name, pooled) for name in BANDS}}


def prepare(df, bundle):
    out = df[["amt", "is_fraud"]].copy()
    out["score"] = score(bundle, inputs(df, "C")).astype(float)
    out["band"] = pd.cut(df.card_prior_count, [-1, 0, 4, 15, 50, 100, np.inf], labels=BANDS)
    return out


def evaluate(name, val, test, default):
    for review in (1, REVIEW_COST, 10, 20):
        for policy, thresholds in policies(val, default, review).items():
            for split, frame in [("validation", val), ("test", test)]:
                for band, part in [("all", frame), *frame.groupby("band", observed=True)]:
                    cutoff = np.array([thresholds[b] for b in part.band])
                    yield dict(scenario=name, split=split, review=review, policy=policy, band=band,
                               threshold=thresholds.get(band, np.nan), **summarize(part, cutoff, review))


def main():
    bundle = load("C")
    val = prepare(enrollment(TRAIN_CSV, True), bundle)
    test = prepare(enrollment(TEST_CSV, False), bundle)
    rows = list(evaluate("reset", val, test, bundle[2]))
    raw = pd.read_parquet(FEATURES_PARQUET, columns=FEATURES + ["split", "cc_num", "trans_date_trans_time", "is_fraud"])
    raw["card_prior_count"] = raw.groupby("cc_num").trans_date_trans_time.rank(method="min") - 1
    val = prepare(raw.loc[raw.split.eq("train") & (raw.trans_date_trans_time >= VAL_START)], bundle)
    test = prepare(raw.loc[raw.split.eq("test")], bundle)
    rows.extend(evaluate("natural", val, test, bundle[2]))
    result = pd.DataFrame(rows)
    ROOT.mkdir(exist_ok=True, parents=True)
    result.to_csv(ROOT / "adaptive_thresholds.csv", index=False)
    print(result.query("review == 5 and split == 'test' and (band == 'all' or policy == 'adaptive')").to_string(index=False))


if __name__ == "__main__":
    main()
