"""Offline calibration of frozen combined scores on three chronological windows."""
import argparse
import json

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit, logit
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss

from calibration_scores import CACHE, ROOT, fingerprint
from tune_threshold import REVIEW_COST

OUT = ROOT / "calibration"


def split(df):
    ts = df.trans_date_trans_time
    return (df[ts < "2020-10-01"], df[(ts >= "2020-10-01") & (ts < "2020-11-01")],
            df[ts >= "2020-11-01"])


def design(p, method):
    p = np.clip(np.asarray(p, dtype=float), 1e-12, 1-1e-12)
    if method == "platt":
        return logit(p)[:, None]
    if method == "beta":
        return np.column_stack((np.log(p), -np.log1p(-p)))
    raise ValueError(method)


def fit(method, p, y):
    if method == "isotonic":
        reg = IsotonicRegression(out_of_bounds="clip").fit(p, y)
        return dict(method=method, x=reg.X_thresholds_.tolist(), y=reg.y_thresholds_.tolist())
    x = design(p, method)

    def objective(w):
        z = (x * w[:-1]).sum(axis=1) + w[-1]
        error = expit(z) - y
        return np.mean(np.logaddexp(0, z) - y*z), np.r_[(error[:, None]*x).mean(axis=0), error.mean()]

    n = x.shape[1]
    solution = minimize(objective, np.r_[np.ones(n), 0.], jac=True, method="L-BFGS-B",
                        bounds=[(0, None)]*n + [(None, None)], options={"gtol": 1e-10, "ftol": 1e-13})
    if not solution.success:
        raise RuntimeError(solution.message)
    return dict(method=method, weights=solution.x.tolist())


def predict(spec, p):
    method = spec["method"]
    if method == "raw":
        return p
    if method == "isotonic":
        return np.interp(p, spec["x"], spec["y"])
    w = spec["weights"]
    return expit(design(p, method) @ w[:-1] + w[-1])


def cutoff(frame, p):
    # Compare every attainable alert set without splitting equal scores.
    order = np.argsort(p)
    scores = p[order]
    missed = np.r_[0, np.cumsum(np.rint(frame.amt.to_numpy()[order]*100) * frame.is_fraud.to_numpy()[order])]
    starts = np.r_[0, np.flatnonzero(np.diff(scores)) + 1, len(p)]
    costs = missed[starts] + (len(p)-starts)*REVIEW_COST*100
    i = starts[costs.argmin()]
    return float(scores[i]) if i < len(p) else float(np.nextafter(scores[-1], np.inf))


def reliability(y, p):
    bins = np.minimum((p*10).astype(int), 9)
    return pd.DataFrame(dict(bin=bins, prediction=p, observed=y)).groupby("bin").agg(
        count=("observed", "size"), mean_score=("prediction", "mean"), fraud_rate=("observed", "mean")).reset_index()


def evaluate(frame, p, threshold):
    y = frame.is_fraud.to_numpy()
    table = reliability(y, p)
    alerts = p >= threshold
    missed = (y == 1) & ~alerts
    loss = frame.amt.to_numpy()[missed].sum()
    return dict(threshold=threshold, mean_score=p.mean(), prevalence=y.mean(),
                brier=brier_score_loss(y, p), log_loss=log_loss(y, p),
                ece=np.average(abs(table.mean_score-table.fraud_rate), weights=table["count"]),
                ap=average_precision_score(y, p), fp=int((alerts & (y == 0)).sum()), fn=int(missed.sum()),
                cost=round(loss + REVIEW_COST * alerts.sum(), 2))


def plot(tables):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 2, figsize=(10, 8), constrained_layout=True)
    for ax, (method, table) in zip(axes.flat, tables.items()):
        ax.plot([0, 1], [0, 1], "--", color="gray")
        ax.scatter(table.mean_score, table.fraud_rate, s=15+12*np.log10(table["count"]), color="#116988")
        ax.set(title=method.title(), xlabel="Mean predicted risk", ylabel="Observed fraud fraction")
    fig.suptitle("November–December 2020 | Larger dots indicate more transactions")
    fig.savefig(OUT / "reliability.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "fit"])
    args = parser.parse_args()
    df = pd.read_parquet(CACHE)
    if df.attrs.get("model_digest") != fingerprint():
        raise ValueError("Refresh calibration_scores.py after model changes")
    train, tune, test = split(df)
    for name, part in zip(["calibration", "threshold", "evaluation"], (train, tune, test)):
        if set(part.is_fraud.unique()) != {0, 1} or not part.score.between(0, 1).all():
            raise ValueError(name)
        print(name, len(part), "frauds", part.is_fraud.sum())
    raw = test.score.to_numpy()
    results = {"original": evaluate(test, raw, .16)}
    specs = {"raw": {"method": "raw"}}
    if args.command == "fit":
        for method in ("platt", "beta", "isotonic"):
            specs[method] = fit(method, train.score.to_numpy(), train.is_fraud.to_numpy())
    tables = {}
    for method, spec in specs.items():
        threshold = cutoff(tune, predict(spec, tune.score.to_numpy()))
        spec["threshold"] = threshold
        p = predict(spec, raw)
        results[method] = evaluate(test, p, threshold)
        tables[method] = reliability(test.is_fraud.to_numpy(), p)
    report = pd.DataFrame.from_dict(results, orient="index").rename_axis("policy")
    print(report.round(8).to_string())
    if args.command == "fit":
        OUT.mkdir(exist_ok=True)
        report.to_csv(OUT / "metrics.csv")
        pd.concat(tables, names=["method"]).reset_index(level=0).to_csv(OUT / "bins.csv", index=False)
        (OUT / "calibrators.json").write_text(json.dumps(dict(model_digest=fingerprint(), specs=specs), indent=2))
        plot(tables)


if __name__ == "__main__":
    main()
