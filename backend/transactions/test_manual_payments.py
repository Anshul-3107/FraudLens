from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .models import Card
from .payments import record_manual_payment


class ManualPaymentTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="payer")
        self.data = dict(merchant="Shop", category="shopping_pos", source="upload",
                         occurred_at=timezone.now(), amount=Decimal("20.00"),
                         merch_lat=12.5, merch_long=77.5)

    def fail_payment(self):
        with patch("transactions.payments.ingest_transaction", side_effect=RuntimeError("offline")):
            with self.assertRaisesRegex(RuntimeError, "offline"):
                record_manual_payment(self.user, self.data)

    def test_failed_payment_removes_new_card(self):
        self.fail_payment()
        self.assertFalse(Card.objects.filter(owner=self.user).exists())

    def test_failed_payment_restores_existing_location(self):
        card = Card.objects.create(owner=self.user, card_ref="existing")
        self.fail_payment()
        card.refresh_from_db()
        self.assertIsNone(card.home_lat)
        self.assertIsNone(card.home_long)

    def test_success_keeps_primary_card_and_location(self):
        with patch("transactions.payments.ingest_transaction") as ingest:
            record_manual_payment(self.user, self.data)
        card = Card.objects.get(owner=self.user)
        self.assertEqual(ingest.call_args.kwargs["card"], card)
        self.assertEqual((card.home_lat, card.home_long), (12.5, 77.5))
