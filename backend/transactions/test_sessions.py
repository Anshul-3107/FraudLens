from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APITestCase

from .authentication import rotate_token


class SessionTests(APITestCase):
    def setUp(self):
        self.credentials = {"username": "session_test", "password": " River-45!Garden-89 "}
        self.user = get_user_model().objects.create_user(**self.credentials)
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    @override_settings(API_TOKEN_TTL_SECONDS=60)
    def test_absolute_expiry_and_reauthentication_with_stale_header(self):
        now = timezone.now()
        Token.objects.filter(user=self.user).update(created=now-timedelta(seconds=59))
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        Token.objects.filter(user=self.user).update(created=now-timedelta(seconds=60))
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.assertFalse(Token.objects.filter(user=self.user).exists())
        response = self.client.post("/api/auth/login/", self.credentials)
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.data["token"], self.token.key)

    def test_login_rotation_and_logout(self):
        response = self.client.post("/api/auth/login/", self.credentials)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + response.data["token"])
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_failed_login_does_not_revoke_token(self):
        data = dict(self.credentials, password="wrong")
        self.assertEqual(self.client.post("/api/auth/login/", data).status_code, 400)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_failed_issuance_rolls_back_password_and_token(self):
        with patch.object(Token.objects, "create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                rotate_token(self.user, new_password="Mountain-47!Snow", current_token=self.token)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.credentials["password"]))
        self.assertTrue(Token.objects.filter(pk=self.token.pk).exists())

    def test_stale_password_or_token_cannot_replace_current_session(self):
        active = rotate_token(self.user)
        with self.assertRaises(AuthenticationFailed):
            rotate_token(self.user, current_token=self.token, new_password="Mountain-47!Snow")
        get_user_model().objects.filter(pk=self.user.pk).update(password="!disabled")
        with self.assertRaises(AuthenticationFailed):
            rotate_token(self.user)
        self.assertTrue(Token.objects.filter(pk=active.pk).exists())

    def test_registration_preserves_password_whitespace(self):
        data = dict(self.credentials, username="second_test")
        self.assertEqual(self.client.post("/api/auth/register/", data).status_code, 201)
        self.assertEqual(self.client.post("/api/auth/login/", data).status_code, 200)
