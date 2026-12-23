"""Account profile, avatar and account deletion endpoints."""
import os
import uuid

from django.contrib.auth import get_user_model
from django.db import transaction as db_transaction
from django.http import FileResponse
from django.urls import reverse
from PIL import Image, UnidentifiedImageError
from rest_framework import permissions, status
from rest_framework.authtoken.models import Token
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from ..cleanup import enqueue
from ..models import Card, UserBehaviorProfile, UserProfile
from ..serializers import DeleteAccountSerializer, DisplayNameSerializer
from .request import request_id, logger


_AVATAR_FORMAT_MAP = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
    "GIF": ("gif", "image/gif"),
}
_EXT_CONTENT_TYPES = {ext: mime for ext, mime in _AVATAR_FORMAT_MAP.values()}


def _build_avatar_url(request, profile):
    version = int(profile.updated_at.timestamp()) if profile.updated_at else 0
    namespace = request.resolver_match.namespace
    path = reverse(f"{namespace}:avatar" if namespace else "avatar")
    return request.build_absolute_uri(f"{path}?v={version}")


class MeView(APIView):
    def get_throttles(self):
        if self.request.method == "DELETE":
            self.throttle_scope = "account_delete"
        return super().get_throttles()

    def get(self, request):
        user = request.user
        avatar_url = None
        profile = UserProfile.objects.filter(user=user).first()
        if profile and profile.avatar:
            avatar_url = _build_avatar_url(request, profile)
        return Response({
            "id": user.id,
            "username": user.username,
            "display_name": profile.display_name if profile else "",
            "email": user.email,
            "is_staff": user.is_staff,
            "card_count": Card.objects.filter(owner=user).count(),
            "avatar_url": avatar_url,
        })

    def patch(self, request):
        serializer = DisplayNameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        profile.display_name = serializer.validated_data["display_name"]
        profile.save(update_fields=["display_name"])
        return self.get(request)

    def delete(self, request):
        serializer = DeleteAccountSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        user = request.user
        user_id = user.id

        with db_transaction.atomic():
            locked = get_user_model().objects.select_for_update().filter(pk=user_id, is_active=True).first()
            if locked is None or locked.password != user.password:
                return Response({"detail": "Account credentials changed."}, status=409)
            profile = UserProfile.objects.select_for_update().filter(user=locked).first()
            if profile and profile.avatar:
                enqueue("avatar", profile.avatar.name)
            user_cards = Card.objects.filter(owner=locked)
            for bp in UserBehaviorProfile.objects.filter(card__in=user_cards):
                # Derive paths from owned card IDs, never arbitrary stored paths.
                if bp.model_artifact_path:
                    enqueue("model", f"card_{bp.card_id}_iso.joblib")
                if bp.usd_model_path:
                    enqueue("model", f"usd_v1/card_{bp.card_id}_iso.joblib")
            # Card.owner uses SET_NULL by default, so delete user's cards explicitly
            # to cascade transactions, alerts, investigations, and behavior profiles.
            user_cards.delete()
            Token.objects.filter(user=user).delete()
            locked.delete()

        if hasattr(request, "session") and request.session:
            request.session.flush()

        logger.info(
            "User account permanently deleted: id=%s request_id=%s",
            user_id,
            request_id(request),
        )
        return Response(
            {"detail": "Account and all associated data deleted."},
            status=status.HTTP_200_OK,
        )


class AvatarUploadView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "avatar_upload"

    def get(self, request):
        profile = UserProfile.objects.filter(user=request.user).first()
        if not profile or not profile.avatar:
            return Response(
                {"error": "No avatar found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        avatar = profile.avatar
        try:
            file_handle = avatar.open("rb")
        except FileNotFoundError:
            return Response(
                {"error": "No avatar found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        ext = os.path.splitext(avatar.name)[1].lstrip(".").lower()
        content_type = _EXT_CONTENT_TYPES.get(ext, "application/octet-stream")
        resp = FileResponse(file_handle, content_type=content_type)
        resp["Content-Disposition"] = "inline"
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "private, no-store"
        return resp

    def post(self, request):
        avatar_file = request.FILES.get("avatar")
        if not avatar_file:
            return Response(
                {"error": "No image file provided under 'avatar'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Limit size to 10MB
        if avatar_file.size > 10 * 1024 * 1024:
            return Response(
                {"error": "Image file too large. Max size is 10MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with Image.open(avatar_file) as img:
                fmt = (img.format or "").upper()
                width, height = img.size
                img.verify()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
            return Response(
                {"error": "Invalid image file. Upload a PNG, JPEG, WEBP, or GIF image."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if fmt not in _AVATAR_FORMAT_MAP:
            return Response(
                {"error": "Unsupported image format. Allowed: PNG, JPEG, WEBP, GIF."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if width <= 0 or height <= 0 or width > 8192 or height > 8192:
            return Response(
                {"error": "Image dimensions must be between 1x1 and 8192x8192."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ext, _ = _AVATAR_FORMAT_MAP[fmt]
        avatar_file.seek(0)
        avatar_file.name = f"{uuid.uuid4().hex}.{ext}"

        with db_transaction.atomic():
            profile, _ = UserProfile.objects.select_for_update().get_or_create(user=request.user)
            if profile.avatar:
                enqueue("avatar", profile.avatar.name)
            profile.avatar = avatar_file
            profile.save()
        return Response({
            "message": "Avatar uploaded successfully.",
            "avatar_url": _build_avatar_url(request, profile),
        }, status=status.HTTP_200_OK)

    def delete(self, request):
        with db_transaction.atomic():
            profile = UserProfile.objects.select_for_update().filter(user=request.user).first()
            if profile and profile.avatar:
                enqueue("avatar", profile.avatar.name)
                profile.avatar = None
                profile.save(update_fields=["avatar", "updated_at"])
        return Response({
            "message": "Avatar removed successfully.",
            "avatar_url": None,
        }, status=status.HTTP_200_OK)
