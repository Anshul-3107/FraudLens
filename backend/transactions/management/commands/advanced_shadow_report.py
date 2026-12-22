"""Aggregate anonymous, rotated advanced shadow telemetry."""
import json
from collections import Counter
from pathlib import Path

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand


def summarize(directory):
    counts = Counter()
    rows = []
    for path in directory.glob("events-*.jsonl*"):
        with path.open(encoding="utf8") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                    counts[row["status"]] += 1
                    if row["status"] == "ok":
                        rows.append(row)
                except (ValueError, KeyError, TypeError):
                    counts["malformed"] += 1
    output = {"events": dict(counts)}
    if not rows:
        return output
    for field in ("baseline_flag", "candidate_flag", "disagreement", "global_disagreement",
                  "fx_fallback", "raw_delta", "raw", "platt"):
        output["mean_" + field] = float(np.mean([r[field] for r in rows]))
    for field in ("baseline_ms", "candidate_ms", "queue_ms", "feature_ms", "inference_ms"):
        output[field] = dict(zip(["p50", "p95", "p99"], np.percentile(
            [r[field] for r in rows], [50, 95, 99]).tolist()))
    output["candidate_only"] = sum(r["disagreement"] and r["candidate_flag"] for r in rows)
    output["baseline_only"] = sum(r["disagreement"] and r["baseline_flag"] for r in rows)
    output["explanation_errors"] = sum("explanation_error" in r for r in rows)
    output["factor_counts"] = dict(Counter(key for r in rows for key in r.get("factors", [])))
    timings = [r["explanation_ms"] for r in rows if "explanation_ms" in r]
    if timings:
        output["explanation_p95_ms"] = float(np.percentile(timings, 95))
    output["drift_status"] = dict(Counter(r.get("drift_status", "not_recorded") for r in rows))
    output["personal_status"] = dict(Counter(r.get("personal_status", "not_recorded") for r in rows))
    available = [r for r in rows if r.get("personal_status") == "available"]
    output["personal_available"] = len(available)
    output["personal_unusual"] = sum(bool(r["personal_unusual"]) for r in available)
    output["unusual_without_global_flag"] = sum(r["personal_unusual"] and not r["candidate_flag"]
                                                 for r in available)
    output["global_flag_without_unusual"] = sum(r["candidate_flag"] and not r["personal_unusual"]
                                                 for r in available)
    personal_times = [r["personal_ms"] for r in rows if "personal_ms" in r]
    if personal_times:
        output["personal_p95_ms"] = float(np.percentile(personal_times, 95))
    known = [r for r in rows if r["label"] is not None]
    output["labeled_rows"] = len(known)
    if known:
        for key in ("raw", "platt"):
            output[key + "_brier"] = float(np.mean([(r[key]-r["label"])**2 for r in known]))
    return output


class Command(BaseCommand):
    help = "Summarize advanced shadow logs. No transaction or profile queries."

    def handle(self, *args, **options):
        directory = getattr(settings, "ADVANCED_SHADOW_DIR", settings.BASE_DIR / "logs/advanced_shadow")
        self.stdout.write(json.dumps(summarize(Path(directory)), indent=2))
