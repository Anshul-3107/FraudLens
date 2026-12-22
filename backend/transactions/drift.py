"""Staging drift statistics. Persist histograms and totals, never individual inputs."""
import hashlib
import json
import logging
import math
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
from django.conf import settings

from .advanced_service import RAW_THRESHOLD

logger = logging.getLogger(__name__)
MIN_ROWS = 500
MIN_POSITIVES = 30
MIN_ALERTS = 30
REFERENCE = "reference.json"


def directory():
    return Path(settings.ADVANCED_SHADOW_DIR) / "drift"


@lru_cache(maxsize=4)
def model_key(root):
    folder = root / "advanced_experiment"
    spec = json.loads((folder / "calibration/calibrators.json").read_text())
    parts = [spec["model_digest"], spec["specs"]["platt"]["weights"], RAW_THRESHOLD, "drift-v1"]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def edges_for(frame):
    edges = {}
    for name in frame:
        x = frame[name].to_numpy(dtype=float)
        if not np.isfinite(x).all():
            raise ValueError("Invalid reference input")
        unique = np.unique(x)
        if len(unique) == 1:
            edges[name] = [float(unique[0]), float(np.nextafter(unique[0], np.inf))]
        elif len(unique) <= 20:
            edges[name] = ((unique[1:] + unique[:-1]) / 2).tolist()
        else:
            cuts = np.unique(np.quantile(x, [.01, .1, .2, .3, .4, .5, .6, .7, .8, .9, .99], method="higher"))
            edges[name] = cuts[cuts > unique[0]].tolist() or [float(unique[1])]
    return edges


def aggregate(values, labels, edges):
    hist = {}
    for key, bins in edges.items():
        x = np.atleast_1d(np.asarray(values[key], dtype=float))
        if not np.isfinite(x).all():
            raise ValueError("Invalid drift input")
        hist[key] = np.bincount(np.searchsorted(bins, x, side="right"), minlength=len(bins)+1).tolist()
    raw = np.atleast_1d(np.asarray(values["raw"], dtype=float))
    prob = np.atleast_1d(np.asarray(values["platt"], dtype=float))
    y = np.atleast_1d(np.asarray(labels, dtype=float))
    if len(y) != len(raw) or any(sum(h) != len(y) for h in hist.values()):
        raise ValueError("Mismatched sample counts")
    known = ~np.isnan(y)
    if not np.isin(y[known], [0, 1]).all() or any(((v < 0) | (v > 1)).any() for v in (raw, prob)):
        raise ValueError("Invalid label or score")
    flags = raw >= RAW_THRESHOLD
    y, p = y[known], prob[known]
    bins = np.minimum((p*10).astype(int), 9)
    return dict(hist=hist, rows=len(raw), alerts=int(flags.sum()), labeled=len(y),
                positives=int(y.sum()), labeled_alerts=int(flags[known].sum()),
                tp=int(y[flags[known]].sum()), squared_error=float(((p-y)**2).sum()),
                residual=np.bincount(bins, weights=p-y, minlength=10).tolist())


def merge(a, b):
    if not a:
        return b
    for key in b:
        if key == "hist":
            for name, counts in b[key].items():
                a[key][name] = [x+y for x, y in zip(a[key][name], counts, strict=True)]
        elif key == "residual":
            a[key] = [x+y for x, y in zip(a[key], b[key], strict=True)]
        else:
            a[key] += b[key]
    return a


def metrics(s):
    result = {key: s[key] for key in ("rows", "alerts", "labeled", "positives", "labeled_alerts")}
    result["alert_rate"] = s["alerts"]/s["rows"]
    enough = s["labeled"] >= MIN_ROWS and s["positives"] >= MIN_POSITIVES
    result.update(precision=s["tp"]/s["labeled_alerts"] if enough and s["labeled_alerts"] >= MIN_ALERTS else None,
                  recall=s["tp"]/s["positives"] if enough else None,
                  brier=s["squared_error"]/s["labeled"] if enough else None,
                  ece=sum(map(abs, s["residual"]))/s["labeled"] if enough else None)
    return result


def psi(left, right):
    a, b = (np.asarray(counts, dtype=float)+.5 for counts in (left, right))
    a, b = a/a.sum(), b/b.sum()
    return float(((b-a)*np.log(b/a)).sum())


def compare(reference, current):
    base = reference["stats"]
    result = dict(reference=metrics(base), current=metrics(current) if current else {"rows": 0},
                  status="insufficient_data", signals=[], recommendation="Collect more observations.")
    if not current or min(current["rows"], base["rows"]) < MIN_ROWS:
        return result
    old, new = result["reference"], result["current"]
    shifts = {key: psi(counts, current["hist"][key]) for key, counts in base["hist"].items()}
    result["psi"] = dict(sorted(shifts.items(), key=lambda v: -v[1]))
    signals = result["signals"]
    for key, value in shifts.items():
        if value >= .1:
            signals.append(("high_shift:" if value >= .25 else "shift:") + key)
    rate = old["alert_rate"]
    se = math.sqrt(rate*(1-rate)*(1/base["rows"]+1/current["rows"]))
    if abs(new["alert_rate"]-rate) > max(.002, 3*se):
        signals.append("alert_rate")
    declines = []
    for key, tolerance in (("precision", .05), ("recall", .05), ("ece", .001), ("brier", .0005)):
        if old[key] is None or new[key] is None:
            continue
        delta = new[key]-old[key]
        if (delta if key in ("ece", "brier") else -delta) >= tolerance:
            declines.append(key)
    signals.extend(declines)
    result["status"] = "review" if signals else "no_signal"
    result["label_status"] = "insufficient" if new["recall"] is None else "available"
    if declines:
        result["recommendation"] = "Verify labels and input quality. Evaluate recalibration or retraining if deterioration persists."
    elif signals:
        result["recommendation"] = "Check traffic mix, currency conversion and capture quality before considering retraining."
    else:
        result["recommendation"] = "Continue monitoring."
    return result


def load_reference():
    reference = json.loads((directory()/REFERENCE).read_text())
    if reference["model"] != model_key(Path(settings.ML_ARTIFACTS_DIR)):
        raise ValueError("Drift reference belongs to another model")
    return reference


def identity(reference):
    return hashlib.sha256(json.dumps(reference, sort_keys=True).encode()).hexdigest()


def store(reference, stats, population, today):
    path = directory()/"daily.sqlite3"
    key = identity(reference)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS daily (ref TEXT, population TEXT, day TEXT, stats TEXT, PRIMARY KEY(ref,population,day))")
        # Merge under SQLite's write lock in a single statement across workers.
        db.create_function("merge_stats", 2, lambda old, new: json.dumps(
            merge(json.loads(old), json.loads(new))))
        where = (key, population, today.isoformat())
        row = db.execute("""INSERT INTO daily VALUES (?,?,?,?)
            ON CONFLICT(ref,population,day) DO UPDATE
            SET stats=merge_stats(daily.stats, excluded.stats) RETURNING stats""",
            (*where, json.dumps(stats))).fetchone()
        total = json.loads(row[0])
        db.execute("DELETE FROM daily WHERE day < ?", ((today-timedelta(days=89)).isoformat(),))
    return total


def window(reference, population, today, days):
    path = directory()/"daily.sqlite3"
    total = {}
    if path.exists():
        with closing(sqlite3.connect(path)) as db:
            for (payload,) in db.execute("SELECT stats FROM daily WHERE ref=? AND population=? AND day BETWEEN ? AND ?",
                    (identity(reference), population, (today-timedelta(days=days-1)).isoformat(), today.isoformat())):
                total = merge(total, json.loads(payload))
    return total


def observe(features, scores, label, population):
    try:
        ref = load_reference()
        values = dict(features, raw=scores.raw, platt=scores.platt, iso_score=scores.iso_score)
        stats = aggregate(values, label if population == "simulated" else None, ref["edges"])
        total = store(ref, stats, population, datetime.now(timezone.utc).date())
        if total["rows"] % MIN_ROWS == 0:
            report = compare(ref, total)
            if report["signals"]:
                logger.warning("Advanced drift review (%s): %s", population, report["signals"])
        return "recorded"
    except FileNotFoundError:
        return "missing_reference"
    except Exception as exc:
        logger.warning("Drift collection unavailable: %s", type(exc).__name__)
        return "error"
