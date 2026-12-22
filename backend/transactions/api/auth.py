"""Registration, login, logout and password changes."""
from django.db import transaction as db_transaction
from rest_framework import permissions, status
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.response import Response
from rest_framework.views import APIView

from ..authentication import rotate_token
from ..serializers import ChangePasswordSerializer, RegisterSerializer
from .request import request_id, logger


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_scope = "auth_register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            logger.warning(
                "Registration rejected request_id=%s: %s",
                request_id(request),
                list(serializer.errors.keys()),
            )
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        with db_transaction.atomic():
            user = serializer.save()
            token = Token.objects.create(user=user)
        logger.info(
            "New user registered: id=%s request_id=%s",
            user.id,
            request_id(request),
        )
        return Response({"token": token.key, "username": user.username}, status=status.HTTP_201_CREATED)


class LoginView(ObtainAuthToken):
    throttle_classes = APIView.throttle_classes
    authentication_classes = []
    throttle_scope = "auth_login"

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            logger.warning(
                "Failed login attempt request_id=%s",
                request_id(request),
            )
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        user = serializer.validated_data["user"]
        token = rotate_token(user)
        logger.info(
            "Successful login for user_id=%s request_id=%s",
            user.id,
            request_id(request),
        )
        return Response({"token": token.key})


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        token_deleted = False
        if hasattr(request, "auth") and isinstance(request.auth, Token):
            request.auth.delete()
            token_deleted = True
        elif hasattr(user, "auth_token"):
            try:
                user.auth_token.delete()
                token_deleted = True
            except Token.DoesNotExist:
                pass
        if hasattr(request, "session") and request.session:
            request.session.flush()
        logger.info(
            "User id=%s logged out (token_revoked=%s) request_id=%s",
            user.id,
            token_deleted,
            request_id(request),
        )
        return Response({"detail": "Successfully logged out. Token revoked."}, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "auth_password_change"

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        user = request.user
        new_token = rotate_token(user, new_password=serializer.validated_data["new_password"],
                                 current_token=request.auth)

        logger.info(
            "Password changed and token rotated for user_id=%s request_id=%s",
            user.id,
            request_id(request),
        )
        return Response(
            {
                "detail": "Password updated successfully.",
                "token": new_token.key,
            },
            status=status.HTTP_200_OK,
        )
