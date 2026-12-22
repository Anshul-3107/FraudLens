"""Verify saved aggregate reports and replay global-only decision controls."""
import json
import numpy as np
import pandas as pd

from personal_experiment import OUT, VARIANTS, evaluate_policy, fingerprint, prepare, split
from tune_threshold import REVIEW_COST


def main():
    train, data = prepare()
    _, _, final = split(data)
    report = pd.read_csv(OUT / "comparison.csv").set_index("policy")
    digest = fingerprint()
    saved = []
    for key in VARIANTS:
        doc = json.loads((OUT / (key + ".json")).read_text())
        assert doc["digest"] == digest
        eligible = train.loc[train.is_fraud.eq(0)] if key == "exclude_known" else train
        counts = eligible.groupby("cc_num").size()
        mask = data.cc_num.map(counts).ge(20)
        assert data.loc[mask, "cc_num"].nunique() == doc["eligible_cards"]
        assert mask.loc[final.index].sum() == doc["calibrator"]["evaluation_rows"]
        saved.extend(doc["rows"])
    for name, col, fixed in [("original_fixed", "original", .2), ("original_retuned", "original", None),
                             ("global_platt", "global_p", None)]:
        saved.append(evaluate_policy(data, name, data[col].to_numpy(), fixed))
    summary = pd.DataFrame(saved).set_index("policy")
    assert summary.index.is_unique and report.index.is_unique
    pd.testing.assert_frame_equal(summary.sort_index(), report.sort_index())
    tp = final.is_fraud.sum() - report.fn
    np.testing.assert_allclose(report.precision, tp/(tp+report.fp))
    np.testing.assert_allclose(report.recall, tp/final.is_fraud.sum())
    print("Verified", len(report), "policies")
    # Diagnostic only. These thresholds came from the respective blended score scales.
    rows = []
    for name in ["full_dynamic", "last100_dynamic", "card_p99_boost", "exclude_known_dynamic"]:
        policy = report.loc[name]
        control = evaluate_policy(data, name, data.global_p.to_numpy(), policy.threshold)
        rows.append(dict(policy=name, threshold=policy.threshold, global_fp=control["fp"],
                         global_fn=control["fn"], global_cost=control["cost"],
                         blend_fp=int(policy.fp), blend_fn=int(policy.fn), blend_cost=policy.cost,
                         blend_missed_usd=round(policy.cost-REVIEW_COST*(tp[name]+policy.fp), 2)))
    result = pd.DataFrame(rows)
    print(result.to_string(index=False))
    result.to_csv(OUT / "threshold_controls.csv", index=False)


if __name__ == "__main__":
    main()
