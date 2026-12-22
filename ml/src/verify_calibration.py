"""Replay frozen calibration results and separate probability from threshold effects."""
import json

import numpy as np
import pandas as pd

from calibrate_global import CACHE, OUT, cutoff, evaluate, fingerprint, predict, reliability, split


def main():
    df = pd.read_parquet(CACHE)
    saved = json.loads((OUT / "calibrators.json").read_text())
    if saved["model_digest"] != df.attrs["model_digest"] or fingerprint() != saved["model_digest"]:
        raise ValueError("Model mismatch")
    _, tune, test = split(df)
    metrics = pd.read_csv(OUT / "metrics.csv").set_index("policy")
    bins = pd.read_csv(OUT / "bins.csv")
    scores = test.score.to_numpy()
    raw_alert = scores >= saved["specs"]["raw"]["threshold"]
    rows = []
    for method, spec in saved["specs"].items():
        threshold = spec["threshold"]
        np.testing.assert_allclose(threshold, cutoff(tune, predict(spec, tune.score.to_numpy())), atol=1e-12)
        p = predict(spec, scores)
        actual = evaluate(test, p, threshold)
        for key, value in actual.items():
            np.testing.assert_allclose(value, metrics.loc[method, key], atol=1e-12)
        table = reliability(test.is_fraud.to_numpy(), p)
        pd.testing.assert_frame_equal(table, bins.loc[bins.method.eq(method), table.columns].reset_index(drop=True))
        equivalent = predict(spec, np.array([.16]))[0]
        rows.append(dict(method=method, changed_vs_retuned_raw=int(((p >= threshold) != raw_alert).sum()),
                         mapped_original_threshold=equivalent,
                         changed_vs_original_at_mapped=int(((p >= equivalent) != (scores >= .16)).sum())))
    for key, value in evaluate(test, scores, .16).items():
        np.testing.assert_allclose(value, metrics.loc["original", key], atol=1e-12)
    report = pd.DataFrame(rows)
    print(report.to_string(index=False))
    report.to_csv(OUT / "decision_replay.csv", index=False)
    print("Relative reductions", 1 - metrics.loc["platt", ["brier", "log_loss", "ece"]] /
          metrics.loc["raw", ["brier", "log_loss", "ece"]])


if __name__ == "__main__":
    main()
