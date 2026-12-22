"""Opt-in PostgreSQL plan comparison using synthetic rows in a Django test DB."""
import json
import os
from statistics import median
from unittest import skipUnless

from django.db import connection
from django.test import TestCase

from .models import Card, Transaction


@skipUnless(os.getenv("BENCHMARK_PLANS") == "1" and connection.vendor == "postgresql",
            "Set BENCHMARK_PLANS=1 on PostgreSQL")
class PaymentPlanTests(TestCase):
    def test_history_and_pagination(self):
        cards = Card.objects.bulk_create([Card(card_ref=str(i)) for i in range(100)])
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO transactions_transaction
                   (card_id, trans_ref, merchant, category, amount, occurred_at, created_at,
                    source, currency, txn_type)
                SELECT (%s::bigint[])[1 + i %% 100], 'plan-' || i, 'Market', 'misc_pos', 10,
                       now() - (i / 500) * interval '1 second', now(), 'upload', 'USD', 'sent'
                FROM generate_series(1, 100000) AS i
            """, [[c.pk for c in cards]])
            cursor.execute("ANALYZE transactions_transaction")
        history = Transaction.objects.filter(card=cards[0])
        self.assertEqual(history.count(), 1000)
        page = history.order_by("-occurred_at", "-id")[:50]
        self.assertEqual(len(list(page)), 50)
        for label, query in [("payment_page", page), ("card_history", history)]:
            plans = [json.loads(query.explain(format="json", analyze=True, buffers=True))[0]
                     for _ in range(7)]
            def nodes(plan):
                yield plan.get("Index Name", plan["Node Type"])
                for child in plan.get("Plans", []):
                    yield from nodes(child)
            print(label, list(nodes(plans[-1]["Plan"])), "median_ms",
                  median(p["Execution Time"] for p in plans), "hits", plans[-1]["Plan"]["Shared Hit Blocks"])
