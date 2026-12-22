"""Shared validation and date boundaries for list and summary queries."""
import math
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, time, timedelta

from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ParseError


def param_choice(params, key, choices):
    value = params.get(key)
    if value and value not in choices:
        raise ParseError(f"'{key}' must be one of {', '.join(choices)}.")
    return value or None


def param_card(params):
    key = "card"
    value = params.get(key)
    if value in (None, ""):
        return None
    try:
        card = int(value)
    except ValueError:
        raise ParseError(f"'{key}' must be a whole number.")
    if not 1 <= card <= 2**63 - 1:
        raise ParseError("'card' must be a positive 64-bit integer.")
    return card


def param_amount(params):
    value = params.get("min_amount")
    if value in (None, ""):
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise ParseError("'min_amount' must be a number.")
    if not amount.is_finite():
        raise ParseError("'min_amount' must be a finite number.")
    if not 0 <= amount <= Decimal("9999999999.99") or amount.as_tuple().exponent < -2:
        raise ParseError("'min_amount' must be between 0 and 9999999999.99 with up to two decimal places.")
    return amount


def param_score(params):
    key = "min_score"
    value = params.get(key)
    if value in (None, ""):
        return None
    try:
        val = float(value)
    except ValueError:
        raise ParseError(f"'{key}' must be a number.")
    if not math.isfinite(val):
        raise ParseError(f"'{key}' must be a finite number.")
    if not 0 <= val <= 1:
        raise ParseError("'min_score' must be between 0 and 1.")
    return val


def param_date(params, key):
    value = params.get(key)
    if value in (None, ""):
        return None
    try:
        parsed = parse_date(value)
    except ValueError:
        parsed = None
    if parsed is None:
        raise ParseError(f"'{key}' must be a date like 2020-08-31.")
    return parsed


def filter_payment_dates(qs, params):
    """Inclusive calendar dates, using indexable bounds on occurred_at."""
    start = param_date(params, "date_from")
    end = param_date(params, "date_to")
    if start and end and start > end:
        raise ParseError("'date_from' cannot be later than 'date_to'.")
    zone = timezone.get_current_timezone()
    if start:
        qs = qs.filter(occurred_at__gte=datetime.combine(start, time.min, tzinfo=zone))
    if end and end < date.max:
        qs = qs.filter(occurred_at__lt=datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone))
    return qs
