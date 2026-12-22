"""Personal anomaly scores are diagnostic. Alert decisions use the global model."""
import logging
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from sklearn.ensemble import IsolationForest

from .models import Transaction, UserBehaviorProfile

logger = logging.getLogger("fraudlens.personal_ml")

# Features used for personal Isolation Forest training
PERSONAL_IF_FEATURES = [
    "amt",
    "log_amt",
    "hour",
    "dayofweek",
    "is_night",
    "dist_home_merchant_km",
    "amt_zscore",
    "amt_ratio_to_mean",
    "secs_since_last",
    "txn_count_1h",
    "txn_count_24h",
    "is_new_merchant",
    "is_new_category",
]


def determine_graduation_phase(txn_count: int, has_trained_model: bool) -> tuple[int, float, float]:
    """Report evidence maturity separately from the decision weights."""
    if txn_count < 16:
        phase = 1
    elif txn_count <= 50 or not has_trained_model:
        phase = 2
    else:
        phase = 3 if txn_count <= 100 else 4
    return phase, 1.0, 0.0


def compute_early_drift_score(profile: UserBehaviorProfile, feats: dict) -> float:
    """Computes anomaly heuristic score (0.0 to 1.0) using early personal statistics (Phase 2)."""
    penalty = 0.0

    # 1. Amount deviation
    amt = feats.get("amt", 0.0)
    if profile.avg_amount > 0:
        ratio = amt / profile.avg_amount
        if ratio > 4.0:
            penalty += 0.4
        elif ratio > 2.5:
            penalty += 0.2
        elif ratio < 0.1 and amt > 100:
            penalty += 0.1

    # 2. Unusual timing
    hour = feats.get("hour", 12)
    if profile.active_hours and hour not in profile.active_hours:
        penalty += 0.25

    # 3. Completely novel merchant / category
    if feats.get("is_new_merchant", 0) == 1:
        penalty += 0.15
    if feats.get("is_new_category", 0) == 1:
        penalty += 0.15

    # 4. Unusual frequency
    if feats.get("txn_count_1h", 0) > 3:
        penalty += 0.2

    return min(max(penalty, 0.0), 1.0)


def score_personal_transaction(card, feats: dict, global_score: float, context=None) -> dict:
    """Scores transaction considering both global pre-trained model and user behavioral profile.

    Returns:
        dict: {
            "final_score": float,
            "global_score": float,
            "personal_score": float,
            "global_weight": float,
            "personal_weight": float,
            "phase": int,
            "reasons": list[str]
        }
    """
    profile, _ = UserBehaviorProfile.objects.get_or_create(card=card)
    if context is not None:
        # Ephemeral USD profile uses strictly prior rows. Keep legacy state for rollback.
        if card.card_ref.startswith("unreg_") or "unregistered" in card.label.lower():
            context = {}
        profile = UserBehaviorProfile(**context, is_model_trained=bool(profile.usd_model_path),
                                      model_artifact_path=profile.usd_model_path)
    txn_count = profile.total_txns
    has_model = profile.is_model_trained and bool(profile.model_artifact_path)

    phase, global_weight, personal_weight = determine_graduation_phase(txn_count, has_model)
    personal_score = 0.0
    personal_reasons = []

    if phase >= 3:
        try:
            personal_iso = joblib.load(Path(profile.model_artifact_path))
            df_row = pd.DataFrame([{col: feats[col] for col in PERSONAL_IF_FEATURES}])
            raw_score = -float(personal_iso.score_samples(df_row)[0])
            if not np.isfinite(raw_score):
                raise ValueError("Non-finite anomaly score")
            personal_score = float(np.clip((raw_score - 0.35) / 0.45, 0.0, 1.0))
            if personal_score >= 0.6:
                personal_reasons.append("Unusual personal spending pattern")
        except Exception as exc:
            logger.warning("Personal scoring unavailable (%s)", type(exc).__name__)
            phase = 2
    if phase == 2:
        personal_score = compute_early_drift_score(profile, feats)
        if personal_score >= 0.5:
            personal_reasons.append("Deviation from early personal spending baseline")

    final_score = global_score
    return {
        "final_score": final_score,
        "global_score": global_score,
        "personal_score": personal_score,
        "global_weight": global_weight,
        "personal_weight": personal_weight,
        "phase": phase,
        "personal_reasons": personal_reasons,
    }


@transaction.atomic
def update_behavior_profile_online(card, amount: float, occurred_at, merchant: str, category: str):
    """Incrementally updates rolling summary statistics for the card's behavior profile.
    If the card is an unregistered secondary account, it does not update the primary profile.
    """
    if "unregistered" in card.label.lower() or card.card_ref.startswith("unreg_"):
        logger.info("Skipping behavioral profile update for unregistered card '%s'", card.label)
        return

    profile, _ = UserBehaviorProfile.objects.select_for_update().get_or_create(card=card)
    profile.total_txns += 1
    n = profile.total_txns
    amt = float(amount)

    # Welford's algorithm / rolling update for mean and variance
    old_avg = profile.avg_amount
    new_avg = old_avg + (amt - old_avg) / n
    profile.avg_amount = new_avg

    if n == 1:
        profile.min_amount = amt
        profile.max_amount = amt
        profile.std_amount = 1.0
    else:
        profile.min_amount = min(profile.min_amount, amt)
        profile.max_amount = max(profile.max_amount, amt)
        # Approximate std update
        diff_sq = (amt - old_avg) * (amt - new_avg)
        old_var = (profile.std_amount ** 2)
        new_var = ((n - 2) * old_var + diff_sq) / (n - 1) if n > 1 else 1.0
        profile.std_amount = max(float(np.sqrt(max(new_var, 0.0))), 1.0)

    # Active hours
    h = occurred_at.hour
    if h not in profile.active_hours:
        profile.active_hours = sorted(profile.active_hours + [h])

    # Active days
    d = occurred_at.weekday()
    if d not in profile.active_days:
        profile.active_days = sorted(profile.active_days + [d])

    # Frequent merchants
    merchants = profile.frequent_merchants or []
    merchants.append(merchant)
    profile.frequent_merchants = [m for m, _ in Counter(merchants).most_common(20)]

    # Top categories
    categories = profile.top_categories or []
    categories.append(category)
    profile.top_categories = [c for c, _ in Counter(categories).most_common(10)]

    # Update phase status
    has_model = profile.is_model_trained and bool(profile.model_artifact_path)
    phase, _, _ = determine_graduation_phase(profile.total_txns, has_model)
    profile.graduation_phase = phase
    profile.save()


def train_personal_model_for_card(card_id: int) -> dict:
    """Trains a personalized Isolation Forest on the card's historical non-fraud transactions.

    Requires at least 20 historical transactions to train.
    Saves artifact under ml/artifacts/personal/card_<id>_iso.joblib.
    """
    from .ml_service import compute_features
    from .models import Card

    card = Card.objects.get(id=card_id)
    txns = list(
        Transaction.objects.filter(card_id=card.id)
        .exclude(alert__investigations__verdict="confirmed_fraud")
        .order_by("occurred_at")
    )

    if len(txns) < 20:
        return {
            "success": False,
            "error": f"Card has only {len(txns)} transactions. At least 20 are required to train a personal behavioral model.",
        }

    # Extract personal features
    feature_rows = []
    from .fx import historical_usd
    for t in txns:
        amount = t.amount
        if settings.ML_NORMALIZE_CURRENCY:
            amount = historical_usd(t.amount, t.currency, t.source, t.scoring_fx)
            if amount is None:
                continue
        f = compute_features(
            card=card,
            occurred_at=t.occurred_at,
            merchant=t.merchant,
            category=t.category,
            amount=amount,
            merch_lat=t.merch_lat,
            merch_long=t.merch_long,
        )
        feature_rows.append({col: f[col] for col in PERSONAL_IF_FEATURES})

    if len(feature_rows) < 20:
        return {"success": False, "error": "Need at least 20 transactions with supported currency."}
    df = pd.DataFrame(feature_rows)

    # Train personal Isolation Forest
    iso = IsolationForest(
        n_estimators=100,
        contamination=0.03,
        random_state=42,
        n_jobs=-1,
    )
    iso.fit(df)

    # Save artifact
    artifacts_dir = Path(
        getattr(settings, "ML_PERSONAL_DIR", Path(settings.ML_ARTIFACTS_DIR) / "personal")
    )
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    if settings.ML_NORMALIZE_CURRENCY:
        artifacts_dir = artifacts_dir / "usd_v1"
        artifacts_dir.mkdir(exist_ok=True)
    artifact_path = artifacts_dir / f"card_{card.id}_iso.joblib"
    joblib.dump(iso, artifact_path)

    # Update profile
    profile, _ = UserBehaviorProfile.objects.get_or_create(card=card)
    if settings.ML_NORMALIZE_CURRENCY:
        profile.usd_model_path = str(artifact_path)
        profile.save(update_fields=["usd_model_path"])
        phase = determine_graduation_phase(len(feature_rows), True)[0]
    else:
        profile.is_model_trained = True
        profile.model_artifact_path = str(artifact_path)
        profile.last_trained_at = timezone.now()
        profile.graduation_phase = 3 if profile.total_txns <= 100 else 4
        phase = profile.graduation_phase
        profile.save(update_fields=["is_model_trained", "model_artifact_path", "last_trained_at", "graduation_phase"])

    logger.info("Personal behavioral model trained for card %s (%d txns)", card.label, len(txns))
    return {
        "success": True,
        "card_id": card.id,
        "card_label": card.label,
        "txns_trained": len(feature_rows),
        "artifact_path": str(artifact_path),
        "graduation_phase": phase,
    }
