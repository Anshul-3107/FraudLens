"""Linked bank cards and behavior profiles."""
import secrets

from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Card, UserBehaviorProfile
from ..permissions import IsOwnerOrStaff, visible_cards
from ..serializers import CardSerializer, LinkBankAccountSerializer
from .request import logger, request_id


class LinkBankAccountView(APIView):
    """Links a real bank account / card to the user's profile."""
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "account_link"

    def post(self, request):
        serializer = LinkBankAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        account_number = data["account_number"]
        bank_name = data["bank_name"]
        home_lat = data.get("home_lat")
        home_long = data.get("home_long")

        last4 = account_number[-4:]
        card_ref = f"bank_{request.user.id}_{last4}_{secrets.token_hex(3)}"
        label = f"{bank_name} A/c •• {last4}"

        card = Card.objects.create(
            owner=request.user,
            card_ref=card_ref,
            label=label,
            home_lat=home_lat,
            home_long=home_long,
        )

        logger.info("Bank account linked user_id=%s request_id=%s", request.user.pk, request_id(request))
        return Response(CardSerializer(card).data, status=status.HTTP_201_CREATED)


class CardViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CardSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]

    def get_queryset(self):
        return visible_cards(self.request.user).only("id", "label", "owner_id").order_by("id")

    @action(detail=True, methods=["get"])
    def behavior_profile(self, request, pk=None):
        """Returns the personalized behavioral profile statistics for the card."""
        card = self.get_object()
        # Return the default values without creating records during an audit.
        profile = UserBehaviorProfile.objects.filter(card=card).first() or UserBehaviorProfile(card=card)
        return Response({
            "card_id": card.id,
            "card_label": card.label,
            "total_txns": profile.total_txns,
            "graduation_phase": profile.graduation_phase,
            "is_model_trained": profile.is_model_trained,
            "avg_amount": round(profile.avg_amount, 2),
            "std_amount": round(profile.std_amount, 2),
            "min_amount": round(profile.min_amount, 2),
            "max_amount": round(profile.max_amount, 2),
            "top_categories": profile.top_categories,
            "frequent_merchants": profile.frequent_merchants,
            "active_hours": profile.active_hours,
            "active_days": profile.active_days,
            "last_trained_at": profile.last_trained_at,
        })
