"""Read-only staging replay. Report only aggregate counts."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime

from transactions.advanced_service import RAW_THRESHOLD, predict_advanced, score_advanced
from transactions.fx import historical_usd
from transactions.ml_service import _load_module, get_bundle
from transactions.models import Card, Transaction
from transactions.personal_evidence import MIN_ROWS, _load, artifact_path, registered
from transactions.personal_ml_service import PERSONAL_IF_FEATURES
from .prepare_personal_evidence import history_for


def replay_frame():
    ml = get_bundle().features
    extra = _load_module("fraudlens_advanced_features", "advanced_features.py")
    fields = ["card_id", "occurred_at", "merchant", "category", "amount", "currency", "source",
              "scoring_fx", "is_fraud_label", "card__home_lat", "card__home_long", "merch_lat", "merch_long"]
    raw = pd.DataFrame.from_records(Transaction.objects.order_by("card_id", "occurred_at", "pk")
                                    .values_list(*fields).iterator(), columns=fields)
    raw["amt"] = [historical_usd(*args) for args in raw[["amount", "currency", "source", "scoring_fx"]]
                  .itertuples(index=False, name=None)]
    raw = raw.dropna(subset=["amt"]).rename(columns={"card_id": "cc_num", "occurred_at": "trans_date_trans_time",
                                                      "card__home_lat": "lat", "card__home_long": "long"})
    raw["unix_time"] = raw.trans_date_trans_time.dt.as_unit("s").astype("int64")
    # Batch builder also computes unused demographics. Do not query or feed them to models.
    raw["dob"], raw["gender"], raw["city_pop"] = pd.NaT, "", 0
    rows = ml.build_features(raw)
    rows[extra.NAMES] = extra.build(rows)
    return rows, ml.FEATURES + extra.NAMES


def counts(frame):
    fraud = frame.is_fraud_label.eq(True)
    global_flag = frame.raw >= RAW_THRESHOLD
    anomaly = frame.anomaly.eq(True)
    return dict(rows=len(frame), fraud=int(fraud.sum()), global_fp=int((global_flag & ~fraud).sum()),
                global_fn=int((~global_flag & fraud).sum()), unusual=int(anomaly.sum()),
                unusual_fraud=int((anomaly & fraud).sum()),
                extra_fraud=int((~global_flag & anomaly & fraud).sum()),
                extra_false_alerts=int((~global_flag & anomaly & ~fraud).sum()))


class Command(BaseCommand):
    help = "Verify personal evidence models on labeled staging events without writing to Django."

    def add_arguments(self, parser):
        parser.add_argument("--output", type=Path)

    def handle(self, *args, **options):
        if settings.FRAUDLENS_ENV != "staging" or not settings.ML_NORMALIZE_CURRENCY:
            raise CommandError("Use normalized staging settings.")
        before = parse_datetime("2020-06-21T12:14:25Z")
        rows, cols = replay_frame()
        test = rows.loc[(rows.trans_date_trans_time >= before) & rows.is_fraud_label.notna()
                        & rows.source.eq("simulated")].reset_index(drop=True)
        if test.empty:
            raise CommandError("No labeled simulated payments.")
        scores = predict_advanced(test[cols])
        test["raw"] = scores.raw
        test["anomaly"] = pd.Series(pd.NA, index=test.index, dtype="boolean")
        verified, checked, sizes = 0, 0, []
        for card in Card.objects.all():
            if not registered(card):
                continue
            _, targets = history_for(card, before)
            if len(targets) < MIN_ROWS:
                continue
            path = artifact_path(card)
            saved = _load(path, path.stat().st_mtime_ns)
            model = saved["model"]
            if not (saved["version"] == "usd_v1" and saved["card_id"] == card.pk
                    and saved["owner_id"] == card.owner_id and saved["card_created"] == card.created_at
                    and saved["rows"] == len(targets) and saved["through"] == targets[-1][0].occurred_at < before
                    and list(model.feature_names_in_) == PERSONAL_IF_FEATURES
                    and len(model.estimators_) == 100 and -1 <= model.offset_ <= 0):
                raise CommandError("Unexpected personal model metadata")
            sizes.append(len(targets))
            verified += 1
            part = test[test.cc_num.eq(card.pk)]
            if part.empty:
                continue
            values = model.score_samples(part[PERSONAL_IF_FEATURES])
            if not np.isfinite(values).all() or part.card_prior_count.min() < saved["rows"]:
                raise CommandError("Invalid score or insufficient prior history")
            test.loc[part.index, "anomaly"] = values < model.offset_
            i = part.index[0]
            r = test.loc[i]
            live = score_advanced(card=card, amount_usd=r.amt, occurred_at=r.trans_date_trans_time.to_pydatetime(),
                                  merchant=r.merchant, category=r.category, merch_lat=r.merch_lat, merch_long=r.merch_long)
            evidence = live["personal_evidence"]
            if (evidence["status"] != "available" or evidence["unusual"] != test.at[i, "anomaly"]
                    or live["flagged"] != (r.raw >= RAW_THRESHOLD)):
                raise CommandError("Decision mismatch")
            np.testing.assert_allclose([live["raw"], live["fraud_probability"], evidence["anomaly_score"]],
                                       [r.raw, scores.platt[i], -values[0]], atol=1e-7, rtol=0)
            checked += 1
        covered = test[test.anomaly.notna()]
        if not checked:
            raise CommandError("No matching personal models")
        missing = test[test.anomaly.isna()]
        for i, r in missing.iterrows():
            live = score_advanced(card=Card.objects.get(pk=r.cc_num), amount_usd=r.amt,
                                  occurred_at=r.trans_date_trans_time.to_pydatetime(), merchant=r.merchant,
                                  category=r.category, merch_lat=r.merch_lat, merch_long=r.merch_long)
            if live["personal_evidence"]["status"] == "available" or live["flagged"] != (r.raw >= RAW_THRESHOLD):
                raise CommandError("Fallback decision mismatch")
            np.testing.assert_allclose(live["fraud_probability"], scores.platt[i], atol=1e-7, rtol=0)
        result = dict(verified=verified, live_checks=checked, min_training=min(sizes), max_training=max(sizes),
                      all_labeled=len(test), missing_evidence=len(test)-len(covered),
                      fallback_frauds=int(missing.is_fraud_label.sum()),
                      fallback_missed=int((missing.is_fraud_label.eq(True) & (missing.raw < RAW_THRESHOLD)).sum()),
                      replay=counts(covered), final_period=counts(covered[covered.trans_date_trans_time >= "2020-11-01"]))
        text = json.dumps(result, indent=2)
        self.stdout.write(text)
        if options["output"]:
            options["output"].write_text(text + "\n")
