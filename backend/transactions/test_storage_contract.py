from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connections, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Alert, Card, Investigation, Transaction


class StorageTests(TestCase):
    def test_invalid_updates_fail_even_without_serializers(self):
        card = Card.objects.create(card_ref="test")
        payment = Transaction.objects.create(card=card, merchant="Cafe", amount=10,
                                             category="food_dining", trans_ref="test",
                                             occurred_at=timezone.now())
        alert = Alert.objects.create(transaction=payment, threshold=0.25, score=0.5)
        review = Investigation.objects.create(alert=alert, verdict="needs_info")
        for record, fields in [
            (card, dict(home_lat=91, home_long=-181)),
            (payment, dict(amount=0, merch_lat=-91, merch_long=181, txn_type="unknown")),
            (alert, dict(score=-0.1, threshold=1.1, status="unknown")),
            (review, dict(verdict="unknown")),
        ]:
            for key, value in fields.items():
                with self.subTest(key=key), self.assertRaises(IntegrityError), transaction.atomic():
                    type(record).objects.filter(pk=record.pk).update(**{key: value})


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentManualTests(TransactionTestCase):
    def test_first_payments_share_one_primary_card(self):
        owner = get_user_model().objects.create_user(username="first")
        gate = Barrier(6, timeout=15)

        def pay(i):
            try:
                client = APIClient()
                client.force_authenticate(owner)
                gate.wait()
                response = client.post("/api/v1/transactions/", dict(
                    merchant="Market", category="grocery_pos", amount="25.00",
                    currency="USD", occurred_at="2025-02-04T12:00:00Z",
                    merch_lat=i, merch_long=20, trans_ref=str(i),
                ), format="json")
                return response.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(list(pool.map(pay, range(6))), [201] * 6)
        card = Card.objects.get(owner=owner)
        self.assertEqual(card.transactions.count(), 6)
        self.assertEqual(card.behavior_profile.total_txns, 6)
