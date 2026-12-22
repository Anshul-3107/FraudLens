"""Offline per-card experiments. Only the train command fits models."""
import argparse
import json

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from calibrate_global import OUT as CAL, cutoff, evaluate, fit, predict, split
from calibration_scores import CACHE, fingerprint
from config import ARTIFACTS, FEATURES_PARQUET, PROCESSED
from train import IF_FEATURES, SEED

OUT = ARTIFACTS / "personal_experiment"
VARIANTS = ("full", "last20", "last50", "last100", "exclude_known")


def prepare():
    cols = ["cc_num", "trans_num", "split", "trans_date_trans_time", "is_fraud", *IF_FEATURES]
    data = pd.read_parquet(FEATURES_PARQUET, columns=cols)
    data = data.sort_values(["cc_num", "trans_date_trans_time"]).reset_index(drop=True)
    train = data[data.split.eq("train")].copy()
    test = data[data.split.eq("test")].reset_index(drop=True)
    if train.trans_date_trans_time.max() >= test.trans_date_trans_time.min():
        raise ValueError("Training and replay dates overlap")
    original = pd.read_parquet(PROCESSED / "test_predictions.parquet", columns=["trans_num", "score"])
    test["original"] = test.trans_num.map(original.set_index("trans_num").score)
    cached = pd.read_parquet(CACHE)
    spec = json.loads((CAL / "calibrators.json").read_text())
    if fingerprint() != spec["model_digest"] or cached.attrs.get("model_digest") != spec["model_digest"]:
        raise ValueError("Refresh advanced scores and calibration before running")
    for col in ("trans_date_trans_time", "amt", "is_fraud"):
        if not test[col].equals(cached[col].reset_index(drop=True)):
            raise ValueError(f"Cached score alignment failed for {col}")
    test["combined"] = cached.score.to_numpy()
    test["global_p"] = predict(spec["specs"]["platt"], test.combined.to_numpy())
    if not test[["original", "combined", "global_p"]].apply(lambda x: x.between(0, 1).all()).all():
        raise ValueError("Invalid global scores")
    return train, test


def select_history(history, variant):
    if variant == "exclude_known":
        # Optimistic sensitivity bound. No investigation times exist in this dataset.
        return history.loc[history.is_fraud.eq(0)]
    if variant == "full":
        return history
    if variant not in VARIANTS:
        raise ValueError(variant)
    return history.tail(int(variant[4:]))


def drift(part):
    # Unseen cards have no pre-split model. Mirror the backend's early heuristic.
    past, hours, values = 0, set(), []
    for _, group in part.groupby("trans_date_trans_time", sort=False):
        mean = past / len(values) if values else 0.
        for r in group.itertuples():
            ratio = r.amt / mean if mean else 1.
            penalty = .4 if ratio > 4 else .2 if ratio > 2.5 else .1 if ratio < .1 and r.amt > 100 else 0.
            penalty += .25 if hours and r.hour not in hours else 0.
            penalty += .15*(r.is_new_merchant+r.is_new_category) + .2*(r.txn_count_1h > 3)
            values.append(min(1., penalty))
        past += group.amt.sum()
        hours.update(group.hour)
    return np.asarray(values)


def legacy(global_score, personal, prior, trained):
    weight = np.where(prior < 16, 0., np.where((prior <= 50) | ~trained, .15,
                                               np.where(prior <= 100, .50, .70)))
    return global_score*(1-weight) + personal*weight


def dynamic_weight(p, n):
    # A bounded experimental heuristic. Peak influence near uncertain global scores.
    return .25 * (n / (n + 100.)) * (4*p*(1-p))


def score_cards(train, test, variant):
    scores = np.zeros(len(test))
    size = np.zeros(len(test), dtype=int)
    groups = train.groupby("cc_num").indices
    for i, (card, idx) in enumerate(test.groupby("cc_num").indices.items(), 1):
        if card not in groups:
            continue
        history = select_history(train.iloc[groups[card]], variant)
        if len(history) < 20:
            continue
        model = IsolationForest(n_estimators=100, contamination=.03, random_state=SEED, n_jobs=1)
        model.fit(history[IF_FEATURES])
        scores[idx] = -model.score_samples(test.iloc[idx][IF_FEATURES])
        size[idx] = len(history)
        if i % 100 == 0:
            print(variant, "cards processed", i, flush=True)
    return scores, size


def evaluate_policy(test, name, scores, fixed=None):
    _, tune, final = split(test)
    threshold = cutoff(tune, scores[tune.index]) if fixed is None else fixed
    result = evaluate(final, scores[final.index], threshold)
    tp = int(final.is_fraud.sum()) - result["fn"]
    return dict(policy=name, precision=tp/max(tp+result["fp"], 1), recall=tp/final.is_fraud.sum(), **result)


def compare(test, variant, scores, size):
    cal, _, _ = split(test)
    eligible = size >= 20
    ids = cal.index[eligible[cal.index]]
    if len(np.unique(cal.loc[ids, "is_fraud"])) < 2:
        raise ValueError("Insufficient calibration labels")
    spec = fit("platt", scores[ids], cal.loc[ids, "is_fraud"].to_numpy())
    g = test.global_p.to_numpy()
    personal = predict(spec, scores)
    weight = dynamic_weight(g, size)
    blended = g + weight*(personal-g)
    rows = [evaluate_policy(test, variant + "_dynamic", blended),
            evaluate_policy(test, variant + "_10pct", np.where(eligible, .9*g+.1*personal, g))]
    # Report calibration quality on eligible rows alone, independent of the global blend.
    _, _, final = split(test)
    valid = final.index[eligible[final.index]]
    spec["evaluation_rows"] = len(valid)
    for key, risk in (("normalized", np.clip((scores-.35)/.45, 0, 1)), ("platt", personal)):
        spec[key + "_brier"] = float(np.mean((risk[valid]-test.loc[valid, "is_fraud"].to_numpy())**2))
    if variant == "full":
        prior = test.prior.to_numpy()
        raw = np.clip((scores-.35)/.45, 0, 1)
        for _, part in test.loc[~eligible].groupby("cc_num"):
            raw[part.index] = drift(part)
        current = legacy(test.original.to_numpy(), raw, prior, eligible)
        rows.extend([evaluate_policy(test, "backend_fixed", current, .20),
                     evaluate_policy(test, "backend_retuned", current),
                     evaluate_policy(test, "combined_legacy_weights",
                                     legacy(test.combined.to_numpy(), raw, prior, eligible))])
        # Card-specific anomaly thresholds use only calibration-period scores.
        reference = cal.assign(anomaly=scores[cal.index]).groupby("cc_num").anomaly
        limits = reference.quantile(.99).where(reference.size() >= 100)
        threshold = test.cc_num.map(limits).to_numpy()
        gate = eligible & np.isfinite(threshold) & (scores >= threshold)
        boosted = g + np.where(gate, weight*np.maximum(personal-g, 0), 0)
        rows.append(evaluate_policy(test, "card_p99_boost", boosted))
    return rows, spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "train"])
    args = parser.parse_args()
    train, test = prepare()
    counts = train.groupby("cc_num").size()
    test["prior"] = (test.cc_num.map(counts).fillna(0) +
                     test.groupby("cc_num").trans_date_trans_time.rank(method="min")-1)
    print("History rows", len(train), "replay", len(test), "cards", test.cc_num.nunique())
    print("Calibration, selection, evaluation:", [(len(d), int(d.is_fraud.sum())) for d in split(test)])
    rows = [evaluate_policy(test, "original_fixed", test.original.to_numpy(), .20),
            evaluate_policy(test, "original_retuned", test.original.to_numpy()),
            evaluate_policy(test, "global_platt", test.global_p.to_numpy())]
    print(pd.DataFrame(rows).round(6).to_string(index=False), flush=True)
    if args.command == "check":
        return
    OUT.mkdir(exist_ok=True, parents=True)
    for variant in VARIANTS:
        path = OUT / (variant + ".json")
        if path.exists():
            saved = json.loads(path.read_text())
            if saved["digest"] != fingerprint():
                raise ValueError("Existing experiment uses a different global model")
            results = saved["rows"]
            print("Resuming from", variant)
        else:
            scores, size = score_cards(train, test, variant)
            results, spec = compare(test, variant, scores, size)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(digest=fingerprint(), rows=results, calibrator=spec,
                                           eligible_cards=int(test.loc[size >= 20, "cc_num"].nunique())), indent=2))
            tmp.replace(path)
        rows.extend(results)
        pd.DataFrame(rows).to_csv(OUT / "comparison.csv", index=False)
    print(pd.DataFrame(rows).sort_values("cost").round(6).to_string(index=False))


if __name__ == "__main__":
    main()
