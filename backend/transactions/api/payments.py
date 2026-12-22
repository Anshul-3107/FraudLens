"""Transaction lists, manual payments, notification ingestion and summaries."""
from django.db.models import Exists, OuterRef, Value
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ParseError
from rest_framework.response import Response
from rest_framework.views import APIView

from ..dashboard import spending_summary
from ..models import Alert, Transaction
from ..notifications import record_notification
from ..payments import record_manual_payment
from ..permissions import IsOwnerOrStaff, visible_cards
from ..serializers import ProcessNotificationSerializer, TransactionCreateSerializer, TransactionSerializer
from .filters import filter_payment_dates, param_amount, param_card, param_choice


class TransactionViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """GET filters: card, category, search (merchant), date_from, date_to,
    min_amount, flagged=true.
    POST: score and store a new transaction (see create)."""
    action_scopes = {"create": "payment", "process_notification": "notification"}
    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]

    def get_queryset(self):
        p = self.request.query_params
        qs = (
            Transaction.objects.filter(card__in=visible_cards(self.request.user))
            .select_related("card")
            .defer("scoring_fx", "is_fraud_label", "created_at", "card__home_lat",
                   "card__home_long", "card__card_ref", "card__created_at")
        )
        if (card := param_card(p)) is not None:
            qs = qs.filter(card_id=card)
        if category := param_choice(p, "category", Transaction.Category.values):
            qs = qs.filter(category=category)
        if search_term := p.get("search"):
            if len(search_term) > 100:
                raise ParseError("'search' query parameter cannot exceed 100 characters.")
            qs = qs.filter(merchant__icontains=search_term)
        qs = filter_payment_dates(qs, p)
        if (amount := param_amount(p)) is not None:
            qs = qs.filter(amount__gte=amount)
        flagged = p.get("flagged", "").lower()
        if flagged not in ("", "true", "false"):
            raise ParseError("'flagged' must be true or false.")
        if flagged == "true":
            qs = qs.filter(alert__isnull=False).annotate(has_alert=Value(True))
        else:
            qs = qs.annotate(has_alert=Exists(Alert.objects.filter(transaction=OuterRef("pk"))))
        return qs.order_by("-occurred_at", "-id")

    def create(self, request, *args, **kwargs):
        """Body: card (id), occurred_at (ISO time with zone, e.g. 2021-01-05T23:30:00Z),
        merchant, category, amount; optional merch_lat, merch_long, trans_ref, source."""
        serializer = TransactionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        txn, alert, result = record_manual_payment(request.user, serializer.validated_data)
        txn.has_alert = alert is not None
        scoring_resp = {
            "score": round(result["score"], 6),
            "flagged": result["flagged"],
            "threshold": result["threshold"],
            "reasons": result["reasons"],
        }
        if "graduation_phase" in result:
            scoring_resp["graduation_phase"] = result["graduation_phase"]
            scoring_resp["weights"] = result.get("weights")
            scoring_resp["global_score"] = round(result.get("global_score", result["score"]), 6)
            scoring_resp["personal_score"] = round(result.get("personal_score", 0.0), 6)

        return Response(
            {
                "transaction": TransactionSerializer(txn).data,
                "scoring": scoring_resp,
                "alert_id": alert.id if alert else None,
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"])
    def process_notification(self, request):
        """Create a notification payment or replay an earlier response.

        Send one Idempotency-Key per payment. Identical retries return 200,
        conflicting payloads return 409. Unkeyed events use conservative matching.
        """
        payload = request.data
        if isinstance(payload, dict) and payload.get("occurred_at") == "":
            payload = payload.copy()
            payload.pop("occurred_at")
        serializer = ProcessNotificationSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        txn, scoring, alert_id = record_notification(
            request.user, serializer.validated_data, request.headers.get("Idempotency-Key"))
        return Response(
            {"transaction": TransactionSerializer(txn).data, "scoring": scoring, "alert_id": alert_id},
            status=status.HTTP_200_OK if scoring["is_duplicate_enriched"] else status.HTTP_201_CREATED,
        )


class SummaryView(APIView):
    """Numbers for the dashboard. Optional filters: card, date_from, date_to."""

    def get(self, request):
        p = request.query_params
        txns = Transaction.objects.filter(card__in=visible_cards(request.user))
        if (card := param_card(p)) is not None:
            txns = txns.filter(card_id=card)
        txns = filter_payment_dates(txns, p)
        return Response(spending_summary(txns))
