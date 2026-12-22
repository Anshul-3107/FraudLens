"""DRF object-level authorization permissions for FraudLens entities."""
from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import Alert, Card, Investigation, Transaction


def visible_cards(user, request=None):
    """Users only ever see cards that they explicitly own.
    Staff members can view all cards across the system for security auditing and management.
    """
    if not user or not user.is_authenticated:
        return Card.objects.none()
    if user.is_staff:
        return Card.objects.all()
    return Card.objects.filter(owner=user)


class IsOwnerOrStaff(BasePermission):
    """Defense-in-depth object-level permission for FraudLens entities.

    Owners can access their records. Staff can read supported records and
    need both investigation permissions to review another user's alert.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False

        if isinstance(obj, Card):
            card = obj
        elif isinstance(obj, Transaction):
            card = obj.card
        elif isinstance(obj, Alert):
            card = obj.transaction.card
        elif isinstance(obj, Investigation):
            card = obj.alert.transaction.card
        else:
            # Fail closed for any unrecognized or unsupported model/object type
            return False

        if card.owner_id is not None and card.owner_id == user.pk:
            return True
        if user.is_staff and getattr(request, "method", "GET") in SAFE_METHODS:
            return True
        return (
            user.is_staff
            and isinstance(obj, Alert)
            and getattr(view, "action", None) == "investigate"
            and user.has_perms(("transactions.add_investigation", "transactions.change_alert"))
        )


# Aliases for compatibility
IsRecordOwnerOrStaff = IsOwnerOrStaff
IsCardOwnerOrStaff = IsOwnerOrStaff
