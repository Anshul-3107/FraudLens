"""Check database work per API response, excluding token lookup and throttling."""
from datetime import timedelta
import os
from statistics import median
from time import perf_counter

from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import Alert, Card, Investigation, Transaction


class QueryEfficiencyTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="query-check")
        card = Card.objects.create(owner=cls.user, card_ref="benchmark")
        now = timezone.now()
        payments = Transaction.objects.bulk_create([
            Transaction(card=card, trans_ref=str(i), merchant="Shop", amount=10, currency="USD",
                        occurred_at=now-timedelta(hours=i), category="grocery_pos")
            for i in range(1500)
        ])
        alerts = Alert.objects.bulk_create([
            Alert(transaction=t, score=.7, threshold=.2, reasons=[]) for t in payments[:60]
        ])
        Investigation.objects.bulk_create([
            Investigation(alert=alert, analyst=cls.user, verdict="needs_info", notes="x"*500)
            for alert in alerts[1:] for _ in range(20)
        ])
        cls.reviewed = alerts[1]
        cls.latest = Investigation.objects.create(alert=cls.reviewed, analyst=cls.user, verdict="confirmed_fraud")

    def setUp(self):
        self.client.force_authenticate(self.user)

    def test_page_queries(self):
        for path, expected in [("alerts", 2), ("transactions", 2), ("summary", 1), ("investigations", 2)]:
            with self.subTest(path=path):
                url = f"/api/{path}/"
                with CaptureQueriesContext(connection) as queries:
                    response = self.client.get(url)
                query_count = len(queries)
                self.assertEqual(response.status_code, 200)
                if path == "alerts":
                    rows = response.data["results"]
                    self.assertEqual(len(rows), 50)
                    self.assertIsNone(rows[0]["latest_verdict"])
                    self.assertEqual(rows[1]["latest_verdict"], "confirmed_fraud")
                elif path == "summary":
                    self.assertEqual(response.data["alerts_by_status"], {"open": 60})
                    self.assertEqual(response.data["total_spend"], 15000)
                else:
                    self.assertEqual(len(response.data["results"]), 50)
                self.assertEqual(query_count, expected)
                if os.environ.get("BENCHMARK_READS") == "1":
                    timings = []
                    for _ in range(7):
                        start = perf_counter()
                        result = self.client.get(url)
                        timings.append((perf_counter()-start)*1000)
                        self.assertEqual(result.status_code, 200)
                    print(path, query_count, "queries, median ms", round(median(timings), 2))

    def test_latest_verdict_breaks_time_ties_by_id(self):
        self.reviewed.investigations.update(created_at=self.latest.created_at)
        with self.assertNumQueries(1):
            detail = self.client.get(f"/api/alerts/{self.reviewed.pk}/")
        self.assertEqual(detail.data["latest_verdict"], "confirmed_fraud")
        with self.assertNumQueries(1):
            investigation = self.client.get(f"/api/investigations/{self.latest.pk}/")
        self.assertEqual(investigation.data["analyst_name"], self.user.username)
        self.assertEqual(investigation.data["merchant"], "Shop")

    def test_flagged_only_and_transaction_detail(self):
        with self.assertNumQueries(2):
            result = self.client.get("/api/transactions/", {"flagged": "true"})
        self.assertEqual(result.data["count"], 60)
        self.assertTrue(all(row["has_alert"] for row in result.data["results"]))
        with self.assertNumQueries(1):
            detail = self.client.get(f"/api/transactions/{self.reviewed.transaction_id}/")
        self.assertTrue(detail.data["has_alert"])

    def test_summary_counts_statuses_without_multiplying_payments(self):
        self.reviewed.status = Alert.Status.RESOLVED
        self.reviewed.save(update_fields=["status"])
        with self.assertNumQueries(1):
            result = self.client.get("/api/summary/")
        self.assertEqual(result.data["alerts_by_status"], {"open": 59, "resolved": 1})
        self.assertEqual(result.data["transaction_count"], 1500)
        self.assertEqual(result.data["total_spend"], 15000)
