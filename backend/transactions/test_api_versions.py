from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import resolve, reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from rest_framework.throttling import SimpleRateThrottle

from .models import Card, UserProfile


class ApiVersionTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = get_user_model().objects.create_user(username="version-check")
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_route_compatibility(self):
        paths = (
            "", "health/", "auth/register/", "auth/login/", "auth/logout/", "auth/me/",
            "auth/change-password/", "auth/avatar/", "accounts/link-bank/", "summary/",
            "exchange-rates/", "chat/richie/", "cards/", "cards/1/", "cards/1/behavior_profile/",
            "transactions/", "transactions/1/", "transactions/process_notification/",
            "alerts/", "alerts/1/", "alerts/1/investigate/", "investigations/", "investigations/1/",
        )
        for path in paths:
            with self.subTest(path=path):
                old = resolve("/api/" + path)
                new = resolve("/api/v1/" + path)
                self.assertEqual(new.namespace, "v1")
                self.assertIs(old.func, new.func)
        self.assertEqual(reverse("transaction-list"), "/api/transactions/")
        self.assertEqual(reverse("v1:transaction-list"), "/api/v1/transactions/")

    def test_links_and_pagination_follow_prefix(self):
        UserProfile.objects.update_or_create(user=self.user, defaults={"avatar": "avatars/test.png"})
        Card.objects.bulk_create([Card(owner=self.user, card_ref=str(i)) for i in range(51)])
        for base in ("/api/", "/api/v1/"):
            root = self.client.get(base).json()
            self.assertIn(base + "cards/", root["cards"])
            page = self.client.get(base + "cards/").json()
            self.assertIn(base + "cards/?page=2", page["next"])
            me = self.client.get(base + "auth/me/")
            self.assertIn(base + "auth/avatar/?v=", me.json()["avatar_url"])
            self.assertIn("no-store", me["Cache-Control"])

    def test_same_validation_and_session_revocation(self):
        old = self.client.get("/api/alerts/?min_score=2")
        new = self.client.get("/api/v1/alerts/?min_score=2")
        self.assertEqual((old.status_code, new.status_code), (400, 400))
        self.assertEqual(old.json(), new.json())
        self.assertEqual(self.client.post("/api/v1/auth/logout/").status_code, 200)
        for base in ("/api/", "/api/v1/"):
            self.assertEqual(self.client.get(base + "auth/me/").status_code, 401)

    @patch.dict(SimpleRateThrottle.THROTTLE_RATES, user="1/minute")
    def test_shared_quota(self):
        self.assertEqual(self.client.get("/api/cards/").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/cards/").status_code, 429)
