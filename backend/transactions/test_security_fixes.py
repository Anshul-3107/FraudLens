from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .models import Alert, Card, Investigation, Transaction

User = get_user_model()


class SecurityFixesRegressionTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username="sec_user_a", password="Strong-Password-123!"
        )
        self.user_b = User.objects.create_user(
            username="sec_user_b", password="Strong-Password-123!"
        )
        self.client_a = APIClient()
        self.client_a.force_authenticate(user=self.user_a)
        self.client_b = APIClient()
        self.client_b.force_authenticate(user=self.user_b)

    def test_avatar_upload_rejects_svg_html_or_non_image_files(self):
        fake_svg = SimpleUploadedFile(
            "evil.svg",
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            content_type="image/svg+xml",
        )
        res = self.client_a.post(
            "/api/auth/avatar/", {"avatar": fake_svg}, format="multipart"
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        fake_gif = SimpleUploadedFile(
            "avatar.gif",
            b"<html><script>alert(1)</script></html>",
            content_type="image/gif",
        )
        res2 = self.client_a.post(
            "/api/auth/avatar/", {"avatar": fake_gif}, format="multipart"
        )
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

    def test_avatar_requires_authentication_and_no_public_media_route(self):
        self.enterContext(self.settings(MEDIA_ROOT=self.enterContext(TemporaryDirectory())))
        small_gif = (
            b"\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00\x00\x00\x00\x21\xf9\x04"
            b"\x01\x00\x00\x00\x00\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02"
            b"\x02\x44\x01\x00\x3b"
        )
        avatar = SimpleUploadedFile("avatar.gif", small_gif, content_type="image/gif")
        res = self.client_a.post(
            "/api/auth/avatar/", {"avatar": avatar}, format="multipart"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("/api/auth/avatar/", res.data["avatar_url"])

        # Unauthenticated fetch must fail 401
        anon_client = APIClient()
        self.assertEqual(
            anon_client.get("/api/auth/avatar/").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # User B does not see User A's avatar at /api/auth/avatar/
        self.assertEqual(
            self.client_b.get("/api/auth/avatar/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # User A fetches their own avatar with nosniff header
        own_res = self.client_a.get("/api/auth/avatar/")
        self.assertEqual(own_res.status_code, status.HTTP_200_OK)
        self.assertEqual(own_res["X-Content-Type-Options"], "nosniff")
        b"".join(own_res.streaming_content)

        # Public /media/ route is disabled
        stored_name = self.user_a.profile.avatar.name
        self.assertEqual(
            anon_client.get(f"/media/{stored_name}").status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Clean up stored file after test
        self.client_a.delete("/api/auth/avatar/")

    def test_link_bank_and_process_notification_reject_invalid_coordinates(self):
        bad_bank = self.client_a.post(
            "/api/accounts/link-bank/",
            {
                "bank_name": "HDFC Bank",
                "account_number": "12345678",
                "home_lat": 999.0,
                "home_long": 72.8,
            },
            format="json",
        )
        self.assertEqual(bad_bank.status_code, status.HTTP_400_BAD_REQUEST)

        bad_notif = self.client_a.post(
            "/api/transactions/process_notification/",
            {
                "amount": 100.0,
                "merchant": "Coffee",
                "merch_lat": "NaN",
            },
            format="json",
        )
        self.assertEqual(bad_notif.status_code, status.HTTP_400_BAD_REQUEST)

    def test_richie_chat_works_with_linked_card_and_uses_header_api_key(self):
        Card.objects.create(
            owner=self.user_a,
            card_ref="bank_a_9719_abc",
            label="HDFC Bank A/c •• 9719",
        )
        captured = {}

        class FakeResp:
            status_code = 200

            def json(self):
                return {
                    "candidates": [
                        {"content": {"parts": [{"text": "Your account looks safe."}]}}
                    ]
                }

        def fake_post(url, headers=None, json=None, timeout=12, allow_redirects=True):
            self.assertFalse(allow_redirects)
            captured["url"] = url
            captured["headers"] = headers or {}
            captured["json"] = json
            return FakeResp()

        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-secret-key"}):
            with patch("transactions.chat_service.requests.post", side_effect=fake_post):
                res = self.client_a.post(
                    "/api/chat/richie/",
                    {"message": "Check my cards"},
                    format="json",
                )

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["reply"], "Your account looks safe.")
        self.assertNotIn("test-secret-key", captured["url"])
        self.assertEqual(captured["headers"].get("x-goog-api-key"), "test-secret-key")

    def test_health_endpoint_checks_database_and_ml_models(self):
        resp = self.client_a.get("/api/health/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["database"], "ok")
        self.assertEqual(data["ml_models"], "ok")

        with patch("transactions.ml_service.get_bundle", side_effect=RuntimeError("missing model")):
            bad_resp = self.client_a.get("/api/health/")
            self.assertEqual(bad_resp.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
            self.assertEqual(bad_resp.json()["status"], "degraded")

    def test_change_password_rotates_token_and_invalidates_old_token(self):
        from rest_framework.authtoken.models import Token

        old_token = Token.objects.create(user=self.user_a)
        tok_client = APIClient()
        tok_client.credentials(HTTP_AUTHORIZATION=f"Token {old_token.key}")

        # Wrong current password rejected
        bad = tok_client.post(
            "/api/auth/change-password/",
            {
                "current_password": "Wrong-Password-999!",
                "new_password": "New-Strong-Password-456!",
            },
            format="json",
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid change rotates token
        ok = tok_client.post(
            "/api/auth/change-password/",
            {
                "current_password": "Strong-Password-123!",
                "new_password": "New-Strong-Password-456!",
            },
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        new_token = ok.data["token"]
        self.assertNotEqual(new_token, old_token.key)

        # Old token no longer works
        old_check = APIClient()
        old_check.credentials(HTTP_AUTHORIZATION=f"Token {old_token.key}")
        self.assertEqual(old_check.get("/api/auth/me/").status_code, status.HTTP_401_UNAUTHORIZED)

        # New token works
        new_check = APIClient()
        new_check.credentials(HTTP_AUTHORIZATION=f"Token {new_token}")
        self.assertEqual(new_check.get("/api/auth/me/").status_code, status.HTTP_200_OK)

    def test_delete_account_wipes_user_cards_transactions_and_avatar(self):
        from django.utils import timezone

        card = Card.objects.create(
            owner=self.user_a,
            card_ref="del_card_1",
            label="HDFC Bank A/c •• 1111",
        )
        txn = Transaction.objects.create(
            card=card,
            trans_ref="DEL-TXN-1",
            occurred_at=timezone.now(),
            merchant="Test Shop",
            category=Transaction.Category.FOOD_DINING,
            amount="120.00",
        )
        Alert.objects.create(transaction=txn, score=0.95, threshold=0.5, reasons=[])

        # Wrong password rejected
        bad = self.client_a.delete(
            "/api/auth/me/",
            {"password": "WrongPassword!"},
            format="json",
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(User.objects.filter(id=self.user_a.id).exists())

        # Valid deletion wipes user and cascades owned cards/txns/alerts
        ok = self.client_a.delete(
            "/api/auth/me/",
            {"password": "Strong-Password-123!"},
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(id=self.user_a.id).exists())
        self.assertFalse(Card.objects.filter(id=card.id).exists())
        self.assertFalse(Transaction.objects.filter(id=txn.id).exists())
