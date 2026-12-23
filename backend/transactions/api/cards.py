"""Payment records and behavior profiles."""

from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ..models import Card, UserBehaviorProfile
from ..permissions import IsOwnerOrStaff, visible_cards
from ..serializers import CardSerializer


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
