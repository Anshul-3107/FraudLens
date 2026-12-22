"""Aggregate dashboard spending in one display currency without live FX calls."""
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from rest_framework.exceptions import APIException

from .fx import FALLBACK, valid_rate
from .models import Transaction


class MissingConversion(APIException):
    status_code = 422
    default_detail = "A payment has no supported conversion rate for this summary."
    default_code = "missing_conversion"


def _currency(row):
    # Legacy manual uploads stored client-converted USD with an INR label.
    if row["scoring_fx"] is None and (
        row["source"] == Transaction.Source.SIMULATED
        or (settings.ML_LEGACY_UPLOAD_USD and row["currency"] == "INR"
            and row["source"] in (Transaction.Source.UPLOAD, Transaction.Source.AA_SANDBOX))
    ):
        return "USD"
    return row["currency"]


def _money(value):
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def spending_summary(txns):
    # Payments sharing the same conversion snapshot can be summed in SQL.
    groups = (txns.order_by().annotate(month=TruncMonth("occurred_at"))
              .values("month", "category", "currency", "source", "scoring_fx", "alert__status")
              .annotate(amount=Sum("amount"), count=Count("id")))
    # Until the first non-INR row, retain native totals as well as USD
    # equivalents. This avoids buffering all FX snapshots to decide currency.
    native = _Totals()
    usd = _Totals()
    alerts = Counter()
    estimated = 0
    for row in groups.iterator(chunk_size=256):
        if row["alert__status"] is not None:
            alerts[row["alert__status"]] += row["count"]
        code = _currency(row)
        amount = row["amount"]
        month = row["month"].strftime("%Y-%m")
        if code != "INR":
            native = None
        elif native is not None:
            native.add(row, month, amount)
        if code != "USD":
            snapshot = row["scoring_fx"]
            rate = snapshot.get("rate") if isinstance(snapshot, dict) else None
            if not valid_rate(rate):
                rate = FALLBACK.get(code)
                if rate is None:
                    raise MissingConversion()
                estimated += row["count"]
            elif snapshot.get("source") == "fallback":
                estimated += row["count"]
            amount /= Decimal(str(rate))
        usd.add(row, month, amount)

    if native is not None and native.count:
        return native.response("INR", alerts, 0)
    return usd.response("USD", alerts, estimated)


class _Totals:
    def __init__(self):
        self.total = Decimal(0)
        self.count = 0
        self.categories = defaultdict(lambda: [Decimal(0), 0])
        self.months = defaultdict(lambda: [Decimal(0), 0])

    def add(self, row, month, amount):
        self.total += amount
        self.count += row["count"]
        for bucket in (self.categories[row["category"]], self.months[month]):
            bucket[0] += amount
            bucket[1] += row["count"]

    def response(self, display, alerts, estimated):
        return {
            "currency": display,
            "total_spend": _money(self.total),
            "transaction_count": self.count,
            "alerts_by_status": dict(alerts),
            "estimated_fx_count": estimated,
            "by_category": [
                {"category": key, "total": _money(value), "count": n}
                for key, (value, n) in sorted(self.categories.items(), key=lambda item: (-item[1][0], item[0]))
            ],
            "monthly": [
                {"month": key, "total": _money(value), "count": n}
                for key, (value, n) in sorted(self.months.items())
            ],
        }
