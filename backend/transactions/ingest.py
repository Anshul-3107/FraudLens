import time
import uuid

from django.conf import settings
from django.db import transaction as db_transaction

from .advanced_shadow import enabled, schedule
from .fx import snapshot
from .ml_service import score_transaction
from .models import Alert, Transaction
from .shadow_service import shadow_evaluate_transaction


def ingest_transaction(
    *, card, occurred_at, merchant, category, amount,
    merch_lat=None, merch_long=None,
    source=Transaction.Source.UPLOAD, trans_ref=None, is_fraud_label=None,
    currency="INR", txn_type=Transaction.TxnType.SENT,
):
    """Score a new transaction, store it, and raise an alert if it is flagged.
    Returns (transaction, alert_or_None, scoring_result)."""
    # Scored BEFORE saving, from the card's earlier transactions only.
    currency = currency.strip().upper()
    fx = None
    scoring_amount = amount
    if settings.ML_NORMALIZE_CURRENCY:
        fx = snapshot(currency, occurred_at)
        scoring_amount = float(amount) / fx["rate"]
    capture = {} if enabled() else None
    t0 = time.perf_counter()
    result = score_transaction(
        capture=capture,
        card=card, occurred_at=occurred_at, merchant=merchant, category=category,
        amount=scoring_amount, merch_lat=merch_lat, merch_long=merch_long,
    )
    prod_latency_ms = (time.perf_counter() - t0) * 1000.0

    with db_transaction.atomic():
        txn = Transaction.objects.create(
            trans_ref=trans_ref or uuid.uuid4().hex,
            card=card,
            occurred_at=occurred_at,
            merchant=merchant,
            category=category,
            amount=amount,
            merch_lat=merch_lat,
            merch_long=merch_long,
            source=source,
            currency=currency,
            scoring_fx=fx,
            txn_type=txn_type,
            is_fraud_label=is_fraud_label,
        )
        alert = None
        if result["flagged"]:
            alert = Alert.objects.create(
                transaction=txn,
                score=result["score"],
                threshold=result["threshold"],
                reasons=result["reasons"],
            )

        # In SQLite the insert already owns the write lock. PostgreSQL locks
        # the profile row in update_behavior_profile_online until this commit.
        from .personal_ml_service import update_behavior_profile_online
        update_behavior_profile_online(card=card, amount=amount, occurred_at=occurred_at,
                                       merchant=merchant, category=category)

    schedule(txn, result, prod_latency_ms, capture)

    # Existing standalone shadow experiment.
    shadow_evaluate_transaction(
        transaction_id=txn.id,
        features=result["features"],
        prod_result=result,
        prod_latency_ms=prod_latency_ms,
    )

    return txn, alert, result
