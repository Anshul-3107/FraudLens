from django.conf import settings
from django.db import models


class PendingFileDeletion(models.Model):
    """Cleanup survives a storage outage or process exit after DB commit."""
    kind = models.CharField(max_length=10, choices=[("avatar", "Avatar"), ("model", "Personal model")])
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)


class RateLimitBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    history = models.JSONField(default=dict)
    expires_at = models.FloatField(db_index=True)


class Card(models.Model):
    """A payment card. For the simulated dataset, card_ref is the dataset's card id
    (fake). The owner link is how user accounts see only their own data."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="cards",
    )
    card_ref = models.CharField(max_length=32, unique=True)
    label = models.CharField(max_length=100, blank=True)
    # Home location, used to compute distance-to-merchant at scoring time
    home_lat = models.FloatField(null=True, blank=True)
    home_long = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(home_lat__range=(-90, 90)), name="card_lat_range"),
            models.CheckConstraint(condition=models.Q(home_long__range=(-180, 180)), name="card_lon_range"),
        ]

    def __str__(self):
        return self.label or f"Card {self.card_ref[-4:]}"


class Transaction(models.Model):
    class Source(models.TextChoices):
        SIMULATED = "simulated", "Simulated (Sparkov dataset)"
        UPLOAD = "upload", "User upload"
        AA_SANDBOX = "aa_sandbox", "Account Aggregator sandbox"
        NOTIFICATION = "notification", "Live Notification Auto-capture"
        SMS = "sms", "Live Bank SMS Auto-capture"

    class Category(models.TextChoices):
        ENTERTAINMENT = "entertainment"
        FOOD_DINING = "food_dining"
        GAS_TRANSPORT = "gas_transport"
        GROCERY_NET = "grocery_net"
        GROCERY_POS = "grocery_pos"
        HEALTH_FITNESS = "health_fitness"
        HOME = "home"
        KIDS_PETS = "kids_pets"
        MISC_NET = "misc_net"
        MISC_POS = "misc_pos"
        PERSONAL_CARE = "personal_care"
        SHOPPING_NET = "shopping_net"
        SHOPPING_POS = "shopping_pos"
        TRAVEL = "travel"

    class TxnType(models.TextChoices):
        SENT = "sent", "Money Sent"
        RECEIVED = "received", "Money Received"

    trans_ref = models.CharField(max_length=64, unique=True)
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="transactions")
    occurred_at = models.DateTimeField(db_index=True)
    merchant = models.CharField(max_length=255)
    category = models.CharField(max_length=20, choices=Category.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    merch_lat = models.FloatField(null=True, blank=True)
    merch_long = models.FloatField(null=True, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.SIMULATED)
    currency = models.CharField(max_length=10, default="INR")
    scoring_fx = models.JSONField(null=True, blank=True)
    txn_type = models.CharField(max_length=10, choices=TxnType.choices, default=TxnType.SENT)
    # Ground truth. Only the simulated dataset has it; real data would not.
    is_fraud_label = models.BooleanField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0, amount__lte="9999999999.99"),
                                   name="payment_amount_range"),
            models.CheckConstraint(condition=models.Q(merch_lat__range=(-90, 90)), name="payment_lat_range"),
            models.CheckConstraint(condition=models.Q(merch_long__range=(-180, 180)), name="payment_lon_range"),
            models.CheckConstraint(condition=models.Q(txn_type__in=["sent", "received"]), name="payment_direction"),
        ]
        indexes = [models.Index(fields=["card", "occurred_at", "id"], name="payment_card_time_id_idx")]

    def __str__(self):
        return f"{self.merchant} ${self.amount} ({self.trans_ref[:8]})"


class NotificationReceipt(models.Model):
    """Original scoring response and optional user-scoped retry identifier."""
    transaction = models.OneToOneField(Transaction, on_delete=models.CASCADE, related_name="receipt")
    key_digest = models.CharField(max_length=64, unique=True, null=True)
    payload_digest = models.CharField(max_length=64, blank=True)
    scoring = models.JSONField()


class Alert(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_REVIEW = "in_review", "In review"
        RESOLVED = "resolved", "Resolved"

    transaction = models.OneToOneField(Transaction, on_delete=models.CASCADE, related_name="alert")
    score = models.FloatField()
    threshold = models.FloatField()            # threshold in force when the alert was raised
    reasons = models.JSONField(default=list)   # [{"factor", "impact", "text"}, ...]
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(score__range=(0, 1)), name="alert_score_range"),
            models.CheckConstraint(condition=models.Q(threshold__range=(0, 1)), name="alert_threshold_range"),
            models.CheckConstraint(condition=models.Q(status__in=["open", "in_review", "resolved"]),
                                   name="alert_valid_status"),
        ]

    def __str__(self):
        return f"Alert {self.pk}: score {self.score:.2f} ({self.status})"


class Investigation(models.Model):
    class Verdict(models.TextChoices):
        CONFIRMED_FRAUD = "confirmed_fraud", "Confirmed fraud"
        FALSE_POSITIVE = "false_positive", "False positive"
        NEEDS_INFO = "needs_info", "Needs more information"

    alert = models.ForeignKey(Alert, on_delete=models.CASCADE, related_name="investigations", db_index=False)
    analyst = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="investigations",
    )
    verdict = models.CharField(max_length=20, choices=Verdict.choices)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(verdict__in=["confirmed_fraud", "false_positive", "needs_info"]),
                name="investigation_valid_verdict",
            ),
        ]
        indexes = [
            models.Index(fields=["alert", "-created_at", "-id"], name="investigation_latest_idx"),
        ]

    def __str__(self):
        return f"{self.get_verdict_display()} on alert {self.alert_id}"


class UserBehaviorProfile(models.Model):
    """Stores personalized behavioral statistics and trained isolation model per card.

    Phases track personal evidence maturity. Only the global fraud score
    determines alerts, regardless of the amount of history available.
    """
    card = models.OneToOneField(Card, on_delete=models.CASCADE, related_name="behavior_profile")
    total_txns = models.IntegerField(default=0)
    avg_amount = models.FloatField(default=0.0)
    std_amount = models.FloatField(default=1.0)
    min_amount = models.FloatField(default=0.0)
    max_amount = models.FloatField(default=0.0)
    top_categories = models.JSONField(default=list)  # list of top category codes/names
    frequent_merchants = models.JSONField(default=list)  # list of frequent merchant strings
    active_hours = models.JSONField(default=list)  # list of active transaction hours [0..23]
    active_days = models.JSONField(default=list)  # [0..6]
    usd_model_path = models.CharField(max_length=512, blank=True, default='')
    is_model_trained = models.BooleanField(default=False)
    model_artifact_path = models.CharField(max_length=255, blank=True)
    graduation_phase = models.IntegerField(default=1)  # 1, 2, 3, or 4
    last_trained_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"BehaviorProfile for {self.card.label} (txns={self.total_txns}, phase={self.graduation_phase})"


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    display_name = models.CharField(max_length=40, blank=True, default="")
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user.username}"

