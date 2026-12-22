"""Validation-only leave-one-out and compact XGBoost experiments."""
import argparse
import json

import joblib
import numpy as np
import pandas as pd

from advanced_ablation import ROOT, prepare, metrics
from advanced_features import NAMES
from config import ARTIFACTS
from train import IF_FEATURES, XGB_ISO_FEATURES, train_xgb

OUT = ROOT / "removal"
FULL = XGB_ISO_FEATURES + NAMES
COMPACT = ["mean_amount_7d", "spend_acceleration", "hour_share"]
VARIANTS = {"without_" + col: [x for x in FULL if x != col] for col in NAMES}
VARIANTS["compact"] = XGB_ISO_FEATURES + COMPACT


def verify(model, frame, cols, saved):
    if list(model.feature_names_in_) != cols or saved["features"] != cols:
        raise ValueError("Feature mismatch with saved model")
    actual = metrics(model, frame, cols)
    for key in ("validation_ap", "threshold", "fp", "fn", "total_cost"):
        if not np.isclose(actual[key], saved[key], rtol=1e-8, atol=1e-8):
            raise ValueError(f"Validation mismatch for {key}. Check the data and model versions.")
    return actual


def report(results):
    table = pd.DataFrame.from_dict(results, orient="index").rename_axis("variant")
    for key in ("validation_ap", "total_cost", "fp", "fn"):
        table["delta_" + key] = table[key] - table.loc["combined", key]
    return table.sort_values("validation_ap", ascending=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "train"])
    args = parser.parse_args()
    fit, val = prepare()
    iso = joblib.load(ARTIFACTS / "isolation_forest.joblib")
    val["iso_score"] = -iso.score_samples(val[IF_FEATURES])
    reference = verify(joblib.load(ROOT / "combined.joblib"), val, FULL,
                       json.loads((ROOT / "combined.json").read_text()))
    results = {"combined": reference}
    print("Rows:", len(fit), "validation:", len(val), "combined:", reference, flush=True)
    pending = []
    for name, cols in VARIANTS.items():
        path = OUT / (name + ".json")
        artifact = OUT / (name + ".joblib")
        if path.exists() and artifact.exists():
            results[name] = verify(joblib.load(artifact), val, cols, json.loads(path.read_text()))
            print("Verified", name, flush=True)
        else:
            pending.append((name, cols, artifact, path))
    print("Pending:", len(pending), flush=True)
    if args.command == "train":
        OUT.mkdir(exist_ok=True)
        if pending:
            fit["iso_score"] = -iso.score_samples(fit[IF_FEATURES])
        for name, cols, artifact, path in pending:
            print("Training", name, flush=True)
            model = train_xgb(fit, val, cols)
            result = metrics(model, val, cols)
            temp = artifact.with_suffix(".joblib.tmp")
            joblib.dump(model, temp)
            temp.replace(artifact)
            temp = path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(dict(features=cols, **result), indent=2))
            temp.replace(path)
            results[name] = result
            report(results).to_csv(OUT / "validation.csv")
            print(name, result, flush=True)
        report(results).to_csv(OUT / "validation.csv")
    print(report(results).round(6).to_string())


if __name__ == "__main__":
    main()
