"""Explanations for the combined global model, in uncalibrated log-odds."""
import numpy as np
import pandas as pd

from .ml_service import _load_module, get_bundle


def descriptions(row, ctx):
    n = ctx["count"]
    hour = int(row["hour"])
    category = get_bundle().features.CATEGORIES[int(row["category_code"])].replace("_", " ")

    def prior_payments(count, period):
        noun = "payment" if count == 1 else "payments"
        return f"The card recorded {count} prior {noun} in the last {period}."

    texts = {
        "amount": f"The payment amount used for scoring was USD {row['amt']:,.2f}.",
        "time": f"The payment occurred during the {hour:02d}:00 UTC hour.",
        "category": f"The payment was classified as {category}.",
        "rarity": "The model used an anomaly score based on the combination of payment details.",
        "velocity": prior_payments(int(row["txn_count_1h"]), "hour"),
    }
    if ctx["measured_distance"]:
        texts["location"] = f"The supplied location was {row['dist_home_merchant_km']:.1f} km from the saved home location."
    if not n:
        return texts
    if row["is_new_merchant"] or row["is_new_category"]:
        what = "merchant" if row["is_new_merchant"] else "category"
        texts["novelty"] = f"This {what} has no earlier payment on record for this card."
    else:
        texts["novelty"] = "Both the merchant and category appear in this card's history."
    if ctx["week_count"]:
        texts["mean_amount_7d"] = f"The average payment over the preceding seven days was USD {row['mean_amount_7d']:,.2f}."
    texts["merchant_share"] = f"This merchant appeared in {ctx['merchant_count']} of {n} earlier payments."
    texts["hour_share"] = f"{ctx['same_hour']} of {n} earlier payments occurred during the {hour:02d}:00 UTC hour."
    texts["txn_count_10m"] = prior_payments(int(row["txn_count_10m"]), "10 minutes")
    if ctx["prior_daily"] > 0:
        texts["spend_acceleration"] = (
            f"Payments in the preceding 24 hours totaled USD {ctx['day_total']:,.2f}. "
            f"The six days before that averaged USD {ctx['prior_daily']:,.2f} per day.")
    if ctx["category_count"] >= 5:
        texts["category_amount_ratio"] = (
            f"This payment was USD {row['amt']:,.2f}. Earlier payments in {category} "
            f"averaged USD {ctx['category_mean']:,.2f}.")
    texts["amount_percentile"] = (
        f"This amount has a percentile rank of {100*row['amount_percentile']:.1f} "
        f"among {n} earlier payments, counting ties at their midpoint.")
    days = row["merchant_days_since"]
    if days >= 0:
        gap = "less than one day" if days < 1 else f"about {days:.1f} days"
        texts["merchant_days_since"] = f"The last payment to this merchant was {gap} ago."
    if n >= 5 and ctx["mean"] >= 1:
        texts["amount_cv"] = f"The standard deviation of earlier payment amounts was {row['amount_cv']:.1%} of their average."
    return texts


def explain(model, row, context, top_k=3, minimum=.1):
    base = _load_module("explain", "explain.py")
    advanced = _load_module("fraudlens_advanced_features", "advanced_features.py")
    groups = {**base.GROUPS, **{key: [key] for key in advanced.NAMES}}
    cols = list(model.feature_names_in_)
    members = [key for group in groups.values() for key in group]
    if sorted(members) != sorted(cols):
        raise ValueError("Every input must have exactly one explanation group")
    values = base.shap_contribs(model, pd.DataFrame([row]))[0, :-1]
    if not np.isfinite(values).all():
        raise ValueError("Invalid SHAP contributions")
    effects = dict(zip(cols, values, strict=True))
    texts = descriptions(row, context)
    impacts = {g: sum(float(effects[k]) for k in groups[g]) for g in texts}
    ranked = sorted(impacts, key=impacts.get, reverse=True)
    return [dict(factor=g, impact=round(impacts[g], 3), text=texts[g])
            for g in ranked if impacts[g] >= minimum][:top_k]
