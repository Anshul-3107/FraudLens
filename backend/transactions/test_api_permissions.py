from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import Alert, Card, Investigation, Transaction, UserBehaviorProfile


class ApiPermissionTests(APITestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="owner")
        self.staff = users.create_user(username="auditor", is_staff=True)
        self.other = users.create_user(username="other")
        self.card = Card.objects.create(owner=self.owner, card_ref="owner-card")
        self.payment = dict(merchant="Shop", category="grocery_pos", amount="25.50",
                            occurred_at=timezone.now().isoformat())
        txn = Transaction.objects.create(card=self.card, trans_ref="seed", **self.payment)
        self.alert = Alert.objects.create(transaction=txn, score=.9, threshold=.2, reasons=[])
        self.review = f"/api/alerts/{self.alert.pk}/investigate/"
        self.profile = f"/api/cards/{self.card.pk}/behavior_profile/"
        self.verdict = {"verdict": "confirmed_fraud", "analyst": self.other.pk}

    def grant(self, user, *codes):
        user.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="transactions", codename__in=codes))
        # Django caches permissions on each user instance.
        self.client.force_authenticate(get_user_model().objects.get(pk=user.pk))

    def test_staff_reads_do_not_create_or_count_someone_elses_profile(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/auth/me/").data["card_count"], 0)
        self.assertEqual(self.client.get(self.profile).data["total_txns"], 0)
        self.assertEqual(self.client.get(f"/api/alerts/{self.alert.pk}/").status_code, 200)
        self.assertFalse(UserBehaviorProfile.objects.exists())

    def test_cross_account_payment_rejected_before_any_card_change(self):
        for user in (self.other, self.staff):
            self.client.force_authenticate(user)
            payload = dict(self.payment, card=self.card.pk, merch_lat=21, merch_long=70)
            response = self.client.post("/api/transactions/", payload, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("card", response.data)
            missing = self.client.post("/api/transactions/", dict(payload, card=self.card.pk + 999),
                                       format="json")
            self.assertEqual(missing.status_code, response.status_code)
            self.assertEqual(missing.data, response.data)
        self.card.refresh_from_db()
        self.assertIsNone(self.card.home_lat)
        self.assertEqual(Transaction.objects.count(), 1)
        self.assertFalse(UserBehaviorProfile.objects.exists())

    def test_staff_can_still_record_own_payment(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/transactions/", self.payment, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Card.objects.get(pk=response.data["transaction"]["card"]).owner, self.staff)

    def test_staff_needs_both_permissions_for_cross_account_verdict(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.post(self.review, self.verdict).status_code, 403)
        self.grant(self.staff, "add_investigation")
        self.assertEqual(self.client.post(self.review, self.verdict).status_code, 403)
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, Alert.Status.OPEN)
        self.assertFalse(Investigation.objects.exists())
        self.grant(self.staff, "change_alert")
        self.assertEqual(self.client.post(self.review, self.verdict).status_code, 201)
        self.assertEqual(Investigation.objects.get().analyst, self.staff)
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, Alert.Status.RESOLVED)

    def test_nonstaff_permissions_do_not_expand_account_scope(self):
        self.grant(self.other, "change_alert", "add_investigation")
        self.assertEqual(self.client.post(self.review, self.verdict).status_code, 404)
        self.assertEqual(self.client.get(self.profile).status_code, 404)
        self.assertFalse(Investigation.objects.exists())
        self.assertFalse(UserBehaviorProfile.objects.exists())

    def test_private_response_cache_policy_also_applies_to_errors(self):
        for user, expected in [(None, 401), (self.other, 404), (self.owner, 200)]:
            self.client.force_authenticate(user)
            response = self.client.get(self.profile)
            self.assertEqual(response.status_code, expected)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertIn("private", response["Cache-Control"])
            self.assertIn("Authorization", response["Vary"])
            self.assertIn("Cookie", response["Vary"])
