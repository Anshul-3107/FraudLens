from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient

from .models import Alert, Card, NotificationReceipt, Transaction, UserBehaviorProfile

URL = "/api/transactions/process_notification/"
EVENT = dict(amount="10.00", merchant="Market", last4="4321", currency="USD",
             occurred_at="2025-02-04T12:00:00Z", category="grocery_pos")


class RetryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="owner")
        self.card = Card.objects.create(owner=self.user, card_ref="bank_owner_4321", label="Bank 4321")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def submit(self, key=None, **changes):
        headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
        return self.client.post(URL, dict(EVENT, **changes), format="json", **headers)

    def test_retry_across_versions(self):
        original = self.submit("cross-version")
        self.assertEqual(original.status_code, 201)
        replay = self.client.post("/api/v1/transactions/process_notification/", EVENT,
                                  format="json", HTTP_IDEMPOTENCY_KEY="cross-version")
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.data["transaction"], original.data["transaction"])
        self.assertEqual(Transaction.objects.count(), 1)

    def test_original_result_and_conflicting_key(self):
        original = self.submit("payment-1")
        self.assertEqual(original.status_code, 201)
        with patch("transactions.notifications.ingest_transaction", side_effect=AssertionError):
            retry = self.submit("payment-1", amount=10)
            self.assertEqual(retry.status_code, 200)
            self.assertEqual(retry.data["transaction"], original.data["transaction"])
            self.assertEqual(retry.data["alert_id"], original.data["alert_id"])
            self.assertEqual(retry.data["scoring"], dict(original.data["scoring"], is_duplicate_enriched=True))
            self.assertEqual(self.submit("payment-1", amount="12").status_code, 409)
        self.assertEqual(self.submit("payment-2").status_code, 201)
        self.assertEqual(self.card.behavior_profile.total_txns, 2)

    def test_distinct_payments_are_not_merged(self):
        Card.objects.create(owner=self.user, card_ref="second", label="Bank 1234")
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(self.submit().status_code, 200)
        for changes in [dict(last4="1234"), dict(merchant="Books"), dict(txn_type="received"),
                        dict(currency="INR"), dict(occurred_at="2025-02-04T12:00:01Z")]:
            with self.subTest(**changes):
                self.assertEqual(self.submit(**changes).status_code, 201)
        self.assertEqual(Transaction.objects.count(), 6)
        self.assertEqual(Transaction.objects.order_by("pk").first().txn_type, "sent")

    def test_manual_entry_is_not_a_duplicate(self):
        manual = dict(EVENT, card=self.card.pk)
        manual.pop("last4")
        self.assertEqual(self.client.post("/api/transactions/", manual, format="json").status_code, 201)
        self.assertEqual(self.submit().status_code, 201)

    def test_unknown_card_remains_unregistered(self):
        first = self.submit(last4="9876")
        second = self.submit(last4="9876", amount="15.00")
        self.assertEqual(first.data["transaction"]["card"], second.data["transaction"]["card"])
        self.assertFalse(second.data["scoring"]["is_registered_account"])

    def test_staff_notification_cannot_use_another_owners_card(self):
        self.submit("same-key")
        staff = get_user_model().objects.create_user(username="staff", is_staff=True)
        self.client.force_authenticate(staff)
        response = self.submit("same-key")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Card.objects.get(pk=response.data["transaction"]["card"]).owner, staff)

    def test_failure_rolls_back_payment_alert_profile_and_card(self):
        with patch.object(NotificationReceipt.objects, "create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.submit("retry")
            with self.assertRaises(RuntimeError):
                self.submit("retry2", last4="1111")
        self.assertEqual(Card.objects.count(), 1)
        for model in (Transaction, Alert, UserBehaviorProfile, NotificationReceipt):
            self.assertFalse(model.objects.exists())


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentRetryTests(TransactionTestCase):
    def test_concurrent_first_delivery(self):
        user = get_user_model().objects.create_user(username="parallel")
        card = Card.objects.create(owner=user, card_ref="bank_4321", label="Bank 4321")
        gate = Barrier(4, timeout=15)

        def submit(_):
            try:
                client = APIClient()
                client.force_authenticate(user)
                gate.wait()
                response = client.post(URL, EVENT, format="json", HTTP_IDEMPOTENCY_KEY="one")
                return response.status_code, response.data["transaction"]["id"]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(submit, range(4)))
        self.assertEqual(sorted(code for code, _ in results), [200, 200, 200, 201])
        self.assertEqual(len({pk for _, pk in results}), 1)
        self.assertEqual(card.behavior_profile.total_txns, 1)
        self.assertEqual(Transaction.objects.count(), 1)
        self.assertEqual(NotificationReceipt.objects.count(), 1)
