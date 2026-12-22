"""Compare one new XGBoost input at a time, holding the existing ISO score fixed."""
import argparse
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from advanced_features import NAMES
from config import ARTIFACTS, FEATURES_PARQUET, PROCESSED
from train import VAL_START, IF_FEATURES, XGB_ISO_FEATURES, train_xgb
from tune_threshold import REVIEW_COST, cost_threshold, outcome

CACHE = PROCESSED / "advanced_train.parquet"
ROOT = ARTIFACTS / "advanced_experiment"


def prepare():
    raw = pd.read_parquet(FEATURES_PARQUET, filters=[("split", "==", "train")],
                          columns=["trans_num", "trans_date_trans_time", "is_fraud", *XGB_ISO_FEATURES[:-1]])
    extra = pd.read_parquet(CACHE)
    if not raw.trans_num.is_unique or not raw.trans_num.reset_index(drop=True).equals(extra.trans_num.reset_index(drop=True)):
        raise ValueError("Regenerate advanced_train.parquet from the current feature snapshot")
    if not np.isfinite(extra[NAMES]).all().all():
        raise ValueError("Non-finite features")
    raw[NAMES] = extra[NAMES].to_numpy()
    val = raw.trans_date_trans_time >= VAL_START
    return raw.loc[~val].copy(), raw.loc[val].copy()


def metrics(model, frame, cols):
    scored = frame[["amt", "is_fraud"]].copy()
    scored["score"] = model.predict_proba(frame[cols])[:, 1]
    threshold = cost_threshold(scored, REVIEW_COST)
    return dict(validation_ap=float(average_precision_score(scored.is_fraud, scored.score)),
                **outcome(scored, threshold, REVIEW_COST))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "train"])
    parser.add_argument("--variant", choices=NAMES + ["combined"])
    args = parser.parse_args()
    fit, val = prepare()
    iso = joblib.load(ARTIFACTS / "isolation_forest.joblib")
    val["iso_score"] = -iso.score_samples(val[IF_FEATURES])
    baseline = metrics(joblib.load(ARTIFACTS / "xgb_with_iso.joblib"), val, XGB_ISO_FEATURES)
    print("Fit", len(fit), "Validation", len(val), "Baseline", baseline, flush=True)
    if args.command == "check":
        return
    ROOT.mkdir(exist_ok=True)
    variants = {name: [name] for name in NAMES}
    variants["combined"] = NAMES
    fit["iso_score"] = -iso.score_samples(fit[IF_FEATURES])
    for name, extra in variants.items():
        if args.variant and args.variant != name:
            continue
        cols = XGB_ISO_FEATURES + extra
        print("Training", name, flush=True)
        model = train_xgb(fit, val, cols)
        result = metrics(model, val, cols)
        result.update(delta_ap=result["validation_ap"] - baseline["validation_ap"],
                      delta_cost=result["total_cost"] - baseline["total_cost"])
        joblib.dump(model, ROOT / (name + ".joblib"))
        (ROOT / (name + ".json")).write_text(json.dumps(dict(features=cols, **result), indent=2))
        print(name, result, flush=True)
    rows = [dict(variant="baseline", **baseline)]
    for name in variants:
        path = ROOT / (name + ".json")
        if path.exists():
            rows.append(dict(variant=name, **json.loads(path.read_text())))
    table = pd.DataFrame(rows).drop(columns="features").sort_values("validation_ap", ascending=False)
    table.to_csv(ROOT / "validation.csv", index=False)
    print(table.round(6).to_string(index=False))


if __name__ == "__main__":
    main()
