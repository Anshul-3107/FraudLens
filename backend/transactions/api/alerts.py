"""Alert review and investigation history."""
from django.db import transaction as db_transaction
from django.db.models import OuterRef, Subquery
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ..models import Alert, Investigation
from ..permissions import IsOwnerOrStaff, visible_cards
from ..serializers import AlertSerializer, InvestigationCreateSerializer, InvestigationSerializer
from .filters import param_card, param_choice, param_score
from .request import logger, request_id


ALERT_ORDERING = {
    "score": "score", "-score": "-score",
    "created_at": "created_at", "-created_at": "-created_at",
    "occurred_at": "transaction__occurred_at", "-occurred_at": "-transaction__occurred_at",
}


class AlertViewSet(viewsets.ReadOnlyModelViewSet):
    """Filters: status, card, min_score. Ordering: score, created_at,
    occurred_at (prefix with - for descending). Default is newest first."""
    action_scopes = {"investigate": "investigate"}
    serializer_class = AlertSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]

    def get_queryset(self):
        p = self.request.query_params
        qs = (
            Alert.objects.filter(transaction__card__in=visible_cards(self.request.user))
            .select_related("transaction__card")
        )
        if self.action != "investigate":
            latest = Investigation.objects.filter(alert_id=OuterRef("pk")).order_by("-created_at", "-pk")
            qs = qs.annotate(latest_verdict=Subquery(latest.values("verdict")[:1])).only(
                "score", "threshold", "reasons", "status", "created_at",
                "transaction__occurred_at", "transaction__merchant", "transaction__category",
                "transaction__amount", "transaction__card__label", "transaction__card__owner_id",
            )
        if state := param_choice(p, "status", Alert.Status.values):
            qs = qs.filter(status=state)
        if (card := param_card(p)) is not None:
            qs = qs.filter(transaction__card_id=card)
        if (score := param_score(p)) is not None:
            qs = qs.filter(score__gte=score)
        ordering = ALERT_ORDERING.get(param_choice(p, "ordering", ALERT_ORDERING), "-transaction__occurred_at")
        return qs.order_by(ordering, "-id")

    @action(detail=True, methods=["post"])
    def investigate(self, request, pk=None):
        """Record a verdict. Body: {"verdict": "confirmed_fraud" | "false_positive" |
        "needs_info", "notes": "..."}"""
        alert = self.get_object()   # 404 if the alert is not on one of the user's cards
        serializer = InvestigationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with db_transaction.atomic():
            investigation = Investigation.objects.create(
                alert=alert, analyst=request.user, **serializer.validated_data
            )
            needs_info = investigation.verdict == Investigation.Verdict.NEEDS_INFO
            alert.status = Alert.Status.IN_REVIEW if needs_info else Alert.Status.RESOLVED
            alert.save(update_fields=["status"])
        logger.info(
            "Investigation recorded for Alert #%s by user_id=%s request_id=%s (verdict=%s, status=%s)",
            alert.id,
            request.user.pk, request_id(request),
            investigation.verdict,
            alert.status,
        )
        return Response(InvestigationSerializer(investigation).data, status=status.HTTP_201_CREATED)


class InvestigationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = InvestigationSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]

    def get_queryset(self):
        return (
            Investigation.objects
            .filter(alert__transaction__card__in=visible_cards(self.request.user))
            .select_related("alert__transaction__card", "analyst")
            .only("verdict", "notes", "created_at", "analyst__username",
                  "alert__transaction__merchant", "alert__transaction__amount",
                  "alert__transaction__occurred_at", "alert__transaction__card__owner_id")
            .order_by("-created_at", "-id")
        )
