"""Prepare isolated personal evidence artifacts without updating live profiles."""
import os
from bisect import bisect_left
from tempfile import NamedTemporaryFile

import joblib
import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from sklearn.ensemble import IsolationForest

from transactions.fx import historical_usd
from transactions.ml_service import features_from_history
from transactions.models import Card, Investigation, Transaction
from transactions.personal_evidence import MIN_ROWS, WINDOW, artifact_path, registered
from transactions.personal_ml_service import PERSONAL_IF_FEATURES


def history_for(card, before):
    qs = Transaction.objects.filter(card=card, occurred_at__lt=before).order_by("occurred_at", "pk")
    excluded = Investigation.objects.filter(alert__transaction__card=card,
        created_at__lt=before, verdict=Investigation.Verdict.CONFIRMED_FRAUD).values_list("alert__transaction_id", flat=True)
    excluded = set(excluded)
    history, targets = [], []
    for txn in qs.iterator():
        amount = historical_usd(txn.amount, txn.currency, txn.source, txn.scoring_fx)
        if amount is None:
            continue
        history.append((amount, txn.occurred_at, txn.merchant, txn.category))
        if txn.pk not in excluded and txn.is_fraud_label is not True:
            targets.append((txn, amount))
    return history, targets[-WINDOW:]


def training_frame(card, history, targets):
    times = [h[1] for h in history]
    rows = []
    for txn, amount in targets:
        prior = history[:bisect_left(times, txn.occurred_at)]
        row = features_from_history(prior, card=card, occurred_at=txn.occurred_at, amount=amount,
                                    merchant=txn.merchant, category=txn.category,
                                    merch_lat=txn.merch_lat, merch_long=txn.merch_long)
        rows.append(row)
    return pd.DataFrame(rows, columns=PERSONAL_IF_FEATURES)


def save_model(card, targets, model):
    path = artifact_path(card)
    path.parent.mkdir(exist_ok=True, parents=True)
    payload = dict(version="usd_v1", card_id=card.pk, card_created=card.created_at,
                   owner_id=card.owner_id, rows=len(targets), through=targets[-1][0].occurred_at, model=model)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        name = temp.name
    try:
        joblib.dump(payload, name)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class Command(BaseCommand):
    help = "Check eligible staging cards. Pass --fit to train separate USD anomaly detectors."

    def add_arguments(self, parser):
        parser.add_argument("--fit", action="store_true")
        parser.add_argument("--before", help="Exclusive ISO timestamp with timezone")
        parser.add_argument("--card-id", type=int)

    def handle(self, *args, **options):
        if settings.FRAUDLENS_ENV != "staging" or not settings.ML_NORMALIZE_CURRENCY:
            raise CommandError("Use normalized staging settings.")
        before = parse_datetime(options["before"]) if options["before"] else timezone.now()
        if not before or timezone.is_naive(before):
            raise CommandError("Supply a timestamp with timezone.")
        cards = Card.objects.order_by("pk")
        if options["card_id"] is not None:
            cards = cards.filter(pk=options["card_id"])
        eligible = 0
        for card in cards:
            if not registered(card):
                continue
            history, targets = history_for(card, before)
            if len(targets) < MIN_ROWS:
                continue
            eligible += 1
            if options["fit"]:
                frame = training_frame(card, history, targets)
                model = IsolationForest(n_estimators=100, contamination=.03, random_state=42, n_jobs=1)
                model.fit(frame)
                save_model(card, targets, model)
                if eligible % 10 == 0:
                    self.stdout.write(f"Completed {eligible} cards")
        self.stdout.write(f"Eligible cards: {eligible}. Trained: {eligible if options['fit'] else 0}.")
