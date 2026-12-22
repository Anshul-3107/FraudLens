from decimal import Decimal
import math

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers

from .fx import FALLBACK
from .models import Alert, Card, Investigation, Transaction

User = get_user_model()


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    email = serializers.EmailField(required=False, allow_blank=True)

    def validate_username(self, value):
        value = User.normalize_username(value.strip())
        if len(value) > 150:
            raise serializers.ValidationError("Username cannot exceed 150 characters.")
        if not value:
            raise serializers.ValidationError("Username cannot be blank.")
        if len(value) < 3:
            raise serializers.ValidationError("Username must be at least 3 characters long.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("That username is already taken.")
        return value

    def validate(self, attrs):
        candidate = User(username=attrs["username"], email=attrs.get("email", ""))
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)})
        return attrs

    def create(self, validated_data):
        username = validated_data["username"]
        try:
            with transaction.atomic():
                return User.objects.create_user(
                    username=username, password=validated_data["password"],
                    email=validated_data.get("email", "").strip(),
                )
        except IntegrityError:
            if User.objects.filter(username=username).exists():
                raise serializers.ValidationError({"username": ["That username is already taken."]})
            raise


class CardSerializer(serializers.ModelSerializer):
    class Meta:
        model = Card
        fields = ["id", "label"]


class TransactionSerializer(serializers.ModelSerializer):
    card_label = serializers.CharField(source="card.label", read_only=True)
    has_alert = serializers.BooleanField(read_only=True)

    class Meta:
        model = Transaction
        fields = [
            "id", "trans_ref", "card", "card_label", "occurred_at",
            "merchant", "category", "amount", "source", "currency",
            "txn_type", "has_alert", "merch_lat", "merch_long",
        ]


class LocationSerializer(serializers.Serializer):
    coordinate_prefix = "merch"

    def validate(self, attrs):
        lat, lon = (f"{self.coordinate_prefix}_{suffix}" for suffix in ("lat", "long"))
        if (attrs.get(lat) is None) != (attrs.get(lon) is None):
            missing = lat if attrs.get(lat) is None else lon
            raise serializers.ValidationError({missing: ["Provide both latitude and longitude."]})
        return attrs


class TransactionCreateSerializer(LocationSerializer):
    """Input for POST /api/transactions/. Whether the card belongs to the user is
    checked in the view."""
    currency = serializers.ChoiceField(choices=list(FALLBACK), required=False)
    card = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=2**63 - 1)
    occurred_at = serializers.DateTimeField()
    merchant = serializers.CharField(max_length=255)
    category = serializers.ChoiceField(choices=Transaction.Category.choices)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), max_value=Decimal("10000000.00"))
    merch_lat = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    merch_long = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)
    trans_ref = serializers.CharField(max_length=64, required=False)
    source = serializers.ChoiceField(
        choices=[
            (Transaction.Source.UPLOAD.value, "User upload"),
            (Transaction.Source.AA_SANDBOX.value, "Account Aggregator sandbox"),
        ],
        default=Transaction.Source.UPLOAD.value,
    )

    def validate_merchant(self, value):
        val = value.strip()
        if not val:
            raise serializers.ValidationError("Merchant cannot be empty.")
        return val

    def validate_merch_lat(self, value):
        import math
        if value is not None and not math.isfinite(value):
            raise serializers.ValidationError("merch_lat must be a finite number.")
        return value

    def validate_merch_long(self, value):
        import math
        if value is not None and not math.isfinite(value):
            raise serializers.ValidationError("merch_long must be a finite number.")
        return value

    def validate_trans_ref(self, value):
        if not value:
            return value
        if Transaction.objects.filter(trans_ref=value).exists():
            raise serializers.ValidationError("A transaction with this reference already exists.")
        return value


class AlertTransactionSerializer(serializers.ModelSerializer):
    card_label = serializers.CharField(source="card.label", read_only=True)

    class Meta:
        model = Transaction
        fields = ["id", "card", "card_label", "occurred_at", "merchant", "category", "amount"]


class AlertSerializer(serializers.ModelSerializer):
    transaction = AlertTransactionSerializer(read_only=True)
    latest_verdict = serializers.CharField(read_only=True, allow_null=True)

    class Meta:
        model = Alert
        fields = [
            "id", "score", "threshold", "reasons", "status",
            "created_at", "transaction", "latest_verdict",
        ]


class InvestigationCreateSerializer(serializers.Serializer):
    verdict = serializers.ChoiceField(choices=Investigation.Verdict.choices)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class InvestigationSerializer(serializers.ModelSerializer):
    analyst_name = serializers.CharField(source="analyst.username", read_only=True, default=None)
    merchant = serializers.CharField(source="alert.transaction.merchant", read_only=True)
    amount = serializers.DecimalField(
        source="alert.transaction.amount", max_digits=12, decimal_places=2, read_only=True
    )
    occurred_at = serializers.DateTimeField(source="alert.transaction.occurred_at", read_only=True)

    class Meta:
        model = Investigation
        fields = [
            "id", "alert", "analyst_name", "verdict", "notes", "created_at",
            "merchant", "amount", "occurred_at",
        ]


def _validate_finite_coord(value, name):
    if value is not None and not math.isfinite(value):
        raise serializers.ValidationError(f"{name} must be a finite number.")
    return value


class LinkBankAccountSerializer(LocationSerializer):
    coordinate_prefix = "home"
    bank_name = serializers.CharField(required=False, allow_blank=True, default="Primary Bank", max_length=80)
    account_number = serializers.CharField(min_length=4, max_length=32)
    home_lat = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    home_long = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)

    def validate_bank_name(self, value):
        cleaned = (value or "").strip()
        return cleaned or "Primary Bank"

    def validate_account_number(self, value):
        cleaned = (value or "").strip()
        if not cleaned.isascii() or not cleaned.isdigit():
            raise serializers.ValidationError("Use 4 to 32 digits for the account or card number.")
        return cleaned

    def validate_home_lat(self, value):
        return _validate_finite_coord(value, "home_lat")

    def validate_home_long(self, value):
        return _validate_finite_coord(value, "home_long")


class ProcessNotificationSerializer(LocationSerializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2,
                                      min_value=Decimal("0.01"), max_value=Decimal("10000000.00"))
    merchant = serializers.CharField(required=False, allow_blank=True, default="UPI Merchant", max_length=255)
    category = serializers.CharField(required=False, allow_blank=True, default="misc_pos", max_length=32)
    last4 = serializers.CharField(required=False, allow_blank=True, default="", max_length=16)
    bank_name = serializers.CharField(required=False, allow_blank=True, default="UPI Bank", max_length=60)
    package_name = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    occurred_at = serializers.DateTimeField(required=False, allow_null=True)
    merch_lat = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    merch_long = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)
    source = serializers.CharField(required=False, allow_blank=True, default="notification", max_length=20)
    txn_type = serializers.CharField(required=False, allow_blank=True, default="sent", max_length=20)
    currency = serializers.CharField(required=False, allow_blank=True, default="INR", max_length=10)

    def validate_merchant(self, value):
        cleaned = (value or "").strip()
        return cleaned or "UPI Merchant"

    def validate_bank_name(self, value):
        cleaned = (value or "").strip()
        return cleaned or "UPI Bank"

    def validate_last4(self, value):
        digits = "".join(ch for ch in (value or "").strip() if ch.isdigit())
        if digits:
            return digits[-4:]
        return (value or "").strip()[:4]

    def validate_merch_lat(self, value):
        return _validate_finite_coord(value, "merch_lat")

    def validate_merch_long(self, value):
        return _validate_finite_coord(value, "merch_long")

    def validate_currency(self, value):
        cleaned = (value or "INR").strip().upper()
        if settings.ML_NORMALIZE_CURRENCY and cleaned not in FALLBACK:
            raise serializers.ValidationError("Unsupported currency.")
        return cleaned[:10] or "INR"


class RichieChatSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=1000, trim_whitespace=True)
    history = serializers.ListField(required=False, default=list, max_length=12)

    def validate_message(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Message cannot be empty.")
        return value.strip()

    def validate_history(self, value):
        sanitized = []
        for turn in value[-6:]:
            if not isinstance(turn, dict):
                continue
            sender = "user" if turn.get("sender") == "user" else "richie"
            text = str(turn.get("text") or "").strip()[:1000]
            if text:
                sanitized.append({"sender": sender, "text": text})
        return sanitized


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        user = self.context["request"].user
        try:
            validate_password(value, user=user)
        except DjangoValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True, trim_whitespace=False)

    def validate_password(self, value):
        user = self.context["request"].user
        if user.has_usable_password():
            if not value or not user.check_password(value):
                raise serializers.ValidationError("Password confirmation is incorrect.")
        return value

    def validate(self, attrs):
        user = self.context["request"].user
        if user.has_usable_password() and "password" not in attrs:
            raise serializers.ValidationError({"password": ["Password is required to delete your account."]})
        return attrs
