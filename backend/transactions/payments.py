"""Resolve the owner's card and persist a validated manual payment."""
from contextlib import nullcontext
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from .ingest import ingest_transaction
from .models import Card, Transaction


def record_manual_payment(user, data):
    cards = Card.objects.filter(owner=user)
    if data.get("card") is not None:
        card = cards.filter(pk=data["card"]).first()
        if card is None:
            raise ValidationError({"card": "No card with that id on your account."})
    else:
        card = cards.first()

    lat, lon = data.get("merch_lat"), data.get("merch_long")
    set_home = lat is not None and lon is not None and (card is None or card.home_lat is None)
    reference = data.get("trans_ref")
    # Card setup must roll back with a failed payment. Otherwise ingestion
    # owns the write transaction so model inference can run outside it.
    setup = transaction.atomic() if card is None or set_home else nullcontext()
    try:
        with setup:
            if card is None:
                # Match notification ingestion's owner-first lock order.
                get_user_model().objects.select_for_update().only("pk").get(pk=user.pk)
                # Allow concurrent payment inserts to check the card FK while
                # serializing location changes. A full row lock can deadlock
                # against a writer that already holds the behavior profile.
                card = cards.select_for_update(no_key=True).first()
            elif set_home:
                card = cards.select_for_update(no_key=True).filter(pk=card.pk).first()
                if card is None:
                    raise ValidationError({"card": "No card with that id on your account."})
            if card is None:
                card = Card.objects.create(
                    owner=user, card_ref=f"primary_{user.pk}_{secrets.token_hex(3)}",
                    label="Primary Account •• 0001",
                    home_lat=lat if set_home else None, home_long=lon if set_home else None,
                )
            elif set_home and card.home_lat is None:
                card.home_lat, card.home_long = lat, lon
                card.save(update_fields=["home_lat", "home_long"])

            return ingest_transaction(
                card=card, occurred_at=data["occurred_at"], merchant=data["merchant"],
                category=data["category"], amount=data["amount"], merch_lat=lat,
                merch_long=lon, source=data["source"], trans_ref=reference,
                currency=data.get("currency", "USD" if settings.ML_NORMALIZE_CURRENCY else "INR"),
            )
    except IntegrityError:
        if reference and Transaction.objects.filter(trans_ref=reference).exists():
            raise ValidationError({"trans_ref": "A transaction with this reference already exists."})
        raise
