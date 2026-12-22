"""Build or inspect aggregate staging drift baselines."""
import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime

from transactions import drift
from transactions.advanced_service import predict_advanced
from .verify_personal_evidence import replay_frame


def historical():
    rows, cols = replay_frame()
    ts = rows.trans_date_trans_time
    eligible = rows.source.eq("simulated") & ts.ge(parse_datetime("2020-06-21T12:14:25Z"))
    rows = rows[eligible & ts.lt("2021-01-01")].reset_index(drop=True)
    scores = predict_advanced(rows[cols])
    values = rows[cols].copy()
    values[["raw", "platt", "iso_score"]] = scores[["raw", "platt", "iso_score"]]
    early = rows.trans_date_trans_time < "2020-10-01"
    late = rows.trans_date_trans_time >= "2020-11-01"
    if min(early.sum(), late.sum()) < drift.MIN_ROWS:
        raise CommandError("Insufficient simulated history to build reference.")
    edges = drift.edges_for(values.loc[early])

    def summarize(mask):
        return drift.aggregate(values.loc[mask], rows.loc[mask, "is_fraud_label"].astype(float), edges)

    ref = dict(model=drift.model_key(Path(settings.ML_ARTIFACTS_DIR)), edges=edges,
               period="2020-06-21T12:14:25Z to 2020-10-01 exclusive", population="simulated",
               stats=summarize(early))
    return ref, summarize(late)


class Command(BaseCommand):
    help = "Advanced drift report for a rolling UTC window, or build the simulated staging reference."

    def add_arguments(self, parser):
        parser.add_argument("--build-reference", action="store_true")
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--population", choices=["simulated", "other"], default="other")
        parser.add_argument("--output", type=Path)

    def handle(self, *args, **options):
        if settings.FRAUDLENS_ENV != "staging" or not settings.ML_NORMALIZE_CURRENCY:
            raise CommandError("Use normalized staging settings.")
        if options["build_reference"]:
            ref, current = historical()
            folder = drift.directory()
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / drift.REFERENCE
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(ref, sort_keys=True, allow_nan=False))
            tmp.replace(path)
            details = dict(population="simulated", period="2020-11-01 to 2021-01-01 exclusive")
        else:
            days = options["days"]
            if not 1 <= days <= 90:
                raise CommandError("Choose between 1 and 90 days.")
            try:
                ref = drift.load_reference()
            except (FileNotFoundError, ValueError) as exc:
                raise CommandError("Missing or incompatible reference. Check model and run --build-reference.") from exc
            today = datetime.now(timezone.utc).date()
            current = drift.window(ref, options["population"], today, days)
            details = dict(population=options["population"], through_utc=today.isoformat(), days=days)
        result = drift.compare(ref, current)
        result.update(details, reference_population=ref["population"], reference_period=ref["period"])
        text = json.dumps(result, indent=2, allow_nan=False)
        self.stdout.write(text)
        if options["output"]:
            options["output"].write_text(text + "\n")
