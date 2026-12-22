"""Frozen validation winner vs baseline, with enrollment and fraud-history diagnostics."""
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from advanced_ablation import ROOT, NAMES
from advanced_features import build
from audit_cold_start import enrollment
from config import ARTIFACTS, FEATURES_PARQUET, TEST_CSV
from train import IF_FEATURES, XGB_ISO_FEATURES
from tune_threshold import REVIEW_COST, outcome


def main():
    report = pd.read_csv(ROOT / "validation.csv").set_index("variant")
    assert set(report.index) == {"baseline", "combined", *NAMES} and report.index.is_unique
    winner = report.validation_ap.idxmax()
    assert winner == report.total_cost.idxmin() == "combined"
    for name in [*NAMES, winner]:
        meta = json.loads((ROOT / (name + ".json")).read_text())
        model = joblib.load(ROOT / (name + ".joblib"))
        expected = XGB_ISO_FEATURES + (NAMES if name == winner else [name])
        assert expected == meta["features"] == list(model.feature_names_in_)
        for metric in ("validation_ap", "threshold", "fp", "fn", "total_cost"):
            assert np.isclose(meta[metric], report.loc[name, metric])
    print("Verified all ten artifact schemas and summaries", flush=True)
    combined = joblib.load(ROOT / (winner + ".joblib"))
    baseline = joblib.load(ARTIFACTS / "xgb_with_iso.joblib")
    evaluate({"baseline": baseline, winner: combined}, report, ROOT)


def evaluate(models, report, output, benchmark=None):
    iso = joblib.load(ARTIFACTS / "isolation_forest.joblib")
    cols = ["cc_num", "merchant", "category", "trans_date_trans_time", "split", "is_fraud"]
    raw = pd.read_parquet(FEATURES_PARQUET, columns=cols + XGB_ISO_FEATURES[:-1])
    raw = raw.sort_values(["cc_num", "trans_date_trans_time"]).reset_index(drop=True)
    test = raw.split.eq("test")
    extra = build(raw)
    sample = raw.loc[test].copy()
    sample[NAMES] = extra.loc[test]
    # Labels only partition the results. Never pass them into the feature builder or models.
    first = raw.trans_date_trans_time.where(raw.is_fraud.eq(1)).groupby(raw.cc_num).transform("min")
    prior = (raw.trans_date_trans_time > first).loc[test]
    known = sample.cc_num.isin(raw.loc[~test, "cc_num"])
    cold = enrollment(TEST_CSV, False)
    cold[NAMES] = build(cold)
    rows = []
    for frame, masks in [(sample, {"test": test.loc[test], "known_cards": known,
                                   "no_prior_fraud": ~prior, "prior_fraud": prior}),
                         (cold, {"reset": cold.card_prior_count < 16, "first": cold.card_prior_count == 0})]:
        frame["iso_score"] = -iso.score_samples(frame[IF_FEATURES])
        if benchmark and frame is sample:
            benchmark(models, frame)
        for name, clf in models.items():
            frame["score"] = clf.predict_proba(frame[clf.feature_names_in_])[:, 1]
            for group, mask in masks.items():
                d = frame.loc[mask]
                rows.append(dict(sample=group, variant=name, rows=len(d),
                                 ap=average_precision_score(d.is_fraud, d.score),
                                 **outcome(d, report.loc[name, "threshold"], REVIEW_COST)))
    result = pd.DataFrame(rows)
    print(result[["sample", "variant", "rows", "ap", "precision", "recall", "fp", "fn", "total_cost"]].round(5).to_string(index=False))
    result.to_csv(output / "test_comparison.csv", index=False)


if __name__ == "__main__":
    main()
