"""Compare the validation AP and cost leaders with the 23-feature reference."""
from time import perf_counter_ns

import joblib
import numpy as np
import pandas as pd

from evaluate_advanced import evaluate
from feature_removal import OUT, ROOT


def benchmark(models, frame):
    # Warm single-row XGBoost calls only. The common ISO score is precomputed.
    sample = frame.sample(220, random_state=42)
    batches = {}
    for key, model in models.items():
        model.set_params(n_jobs=1)
        x = sample[model.feature_names_in_]
        batches[key] = [x.iloc[i:i+1] for i in range(len(x))]
    times = {key: [] for key in models}
    keys = list(models)
    for i in range(len(sample)):
        for key in keys:
            start = perf_counter_ns()
            models[key].predict_proba(batches[key][i])
            times[key].append((perf_counter_ns() - start) / 1000)
        keys = keys[1:] + keys[:1]
    speed = pd.DataFrame([dict(variant=k, median_us=np.median(t[20:]), p95_us=np.percentile(t[20:], 95))
                          for k, t in times.items()])
    print(speed.to_string(index=False), flush=True)
    speed.to_csv(OUT / "speed.csv", index=False)


if __name__ == "__main__":
    report = pd.read_csv(OUT / "validation.csv").set_index("variant")
    names = ["combined", report.validation_ap.idxmax(), report.total_cost.idxmin()]
    models = {k: joblib.load((ROOT if k == "combined" else OUT) / (k + ".joblib")) for k in names}
    evaluate(models, report, OUT, benchmark)
