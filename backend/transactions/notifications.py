"""Route a bank event and commit its payment and retry receipt together."""
from datetime import timedelta
from hashlib import sha256
import json
import re
import secrets

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from .ingest import ingest_transaction
from .models import Card, NotificationReceipt, Transaction


class RetryConflict(APIException):
    status_code = 409
    default_detail = "This Idempotency-Key was already used for a different payment."


def _route(user, data):
    cards = Card.objects.filter(owner=user).order_by("pk")
    registered = cards.exclude(card_ref__startswith="unreg_").exclude(label__istartswith="Unregistered ")
    suffix = data["last4"]
    bank = data["bank_name"]
    if suffix:
        matches = list(registered.filter(label__endswith=suffix))
        if not matches:
            matches = [card for card in registered if card.card_ref == suffix
                       or card.card_ref.endswith("_" + suffix)
                       or card.card_ref.startswith(f"bank_{user.pk}_{suffix}_")]
        if len(matches) > 1:
            matches = [card for card in matches if card.label.casefold().startswith(bank.casefold() + " ")]
            if len(matches) != 1:
                raise ValidationError({"last4": "Ambiguous account. Supply the matching bank name."})
        card = matches[0] if matches else None
    else:
        card = registered.first()
    if card:
        return card, True
    label = f"Unregistered {bank} •• {suffix or 'UPI'}"
    unknown = cards.filter(card_ref__startswith="unreg_", label__istartswith=f"Unregistered {bank} ",
                           label__endswith=" " + (suffix or "UPI")).first()
    if not unknown:
        unknown = Card.objects.create(owner=user, label=label, card_ref="unreg_" + secrets.token_hex(12))
    return unknown, False


def _merchant(value):
    return " ".join(re.findall(r"\w+", value.casefold()))


def _match(card, data, when, source, direction):
    window = timedelta(minutes=3)
    try:
        bounds = (when-window, when+window)
    except OverflowError:
        raise ValidationError({"occurred_at": "Timestamp is outside the supported range."})
    candidates = Transaction.objects.filter(
        card=card, source__in=[Transaction.Source.NOTIFICATION, Transaction.Source.SMS],
        amount=data["amount"], currency=data["currency"], txn_type=direction,
        occurred_at__range=bounds, receipt__key_digest__isnull=True,
    ).select_related("receipt", "alert").order_by("-occurred_at", "-pk")
    merchant = _merchant(data["merchant"])
    if not merchant or merchant == "upi merchant":
        return None
    for txn in candidates:
        previous = _merchant(txn.merchant)
        if txn.source == source:
            # A supplied event time distinguishes back-to-back purchases.
            same_time = (txn.occurred_at == when if data.get("occurred_at")
                         else abs(when-txn.occurred_at) <= timedelta(seconds=10))
            if same_time and merchant == previous:
                return txn
        elif previous == merchant:
            return txn
        elif previous and txn.category == data["category"]:
            # Banks can append a branch name to the merchant's trading name.
            first = merchant.split()[0]
            if len(first) >= 6 and first == previous.split()[0]:
                return txn
    return None


def _replay(txn, registered):
    alert = getattr(txn, "alert", None)
    txn.has_alert = alert is not None
    receipt = getattr(txn, "receipt", None)
    if receipt:
        scoring = dict(receipt.scoring)
    else:
        # Older unflagged rows never stored a score or threshold.
        scoring = _scoring(txn, registered, txn.has_alert, alert.score if alert else None,
                           alert.threshold if alert else None, alert.reasons if alert else [])
    scoring["is_duplicate_enriched"] = True
    return txn, scoring, alert.pk if alert else None


def _scoring(txn, registered, flagged, score, threshold, reasons):
    received = txn.txn_type == Transaction.TxnType.RECEIVED
    return dict(score=round(score, 6) if score is not None else None, flagged=flagged,
                threshold=threshold, reasons=reasons, is_registered_account=registered,
                is_duplicate_enriched=False, routing_destination="review" if flagged else "history",
                card_color="red" if flagged else "green",
                status_label="Needs Action" if flagged else ("Money Received" if received else "Safe"))


@transaction.atomic
def record_notification(user, data, key=None):
    if key is not None and (not key.strip() or len(key) > 128):
        raise ValidationError({"Idempotency-Key": "Provide 1 to 128 characters."})
    # Serialize routing and lookup before creating either a card or a payment.
    if connection.vendor == "sqlite":
        # SQLite has no row locks. Acquire its writer lock before the first read.
        NotificationReceipt.objects.filter(pk=-1).update(payload_digest=F("payload_digest"))
    else:
        get_user_model().objects.select_for_update().only("pk").get(pk=user.pk)
    digest, fingerprint = None, ""
    if key:
        digest = sha256(f"{user.pk}:{key}".encode()).hexdigest()
        fingerprint = sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
        receipt = NotificationReceipt.objects.select_related("transaction__card", "transaction__alert").filter(
            key_digest=digest, transaction__card__owner=user).first()
        if receipt:
            if receipt.payload_digest != fingerprint:
                raise RetryConflict()
            return _replay(receipt.transaction, receipt.scoring["is_registered_account"])

    card, registered = _route(user, data)
    when = data.get("occurred_at") or timezone.now()
    source = Transaction.Source.SMS if data["source"].lower() == "sms" else Transaction.Source.NOTIFICATION
    direction = (Transaction.TxnType.RECEIVED if data["txn_type"].lower() == "received"
                 else Transaction.TxnType.SENT)
    category = data["category"].lower()
    if category not in Transaction.Category.values:
        category = Transaction.Category.MISC_POS
    if not key:
        existing = _match(card, dict(data, category=category), when, source, direction)
        if existing:
            return _replay(existing, registered)

    lat, lon = data.get("merch_lat"), data.get("merch_long")
    if card.home_lat is None and lat is not None and lon is not None:
        card.home_lat, card.home_long = lat, lon
        card.save(update_fields=["home_lat", "home_long"])
    txn, alert, result = ingest_transaction(
        card=card, occurred_at=when, merchant=data["merchant"], category=category,
        amount=data["amount"], merch_lat=lat, merch_long=lon, source=source,
        currency=data["currency"], txn_type=direction)
    txn.has_alert = alert is not None
    scoring = _scoring(txn, registered, result["flagged"], result["score"],
                       result["threshold"], result["reasons"])
    NotificationReceipt.objects.create(transaction=txn, key_digest=digest,
                                       payload_digest=fingerprint, scoring=scoring)
    return txn, scoring, alert.pk if alert else None
