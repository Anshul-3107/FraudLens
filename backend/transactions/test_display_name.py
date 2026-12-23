from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase


class DisplayNameTests(APITestCase):
    def test_update_only_own_display_name_and_reset(self):
        user = get_user_model().objects.create_user(username="alice")
        other = get_user_model().objects.create_user(username="bob")
        url = "/api/v1/auth/me/"
        self.assertIn(self.client.patch(url, {}).status_code, (401, 403))
        self.client.force_authenticate(user)
        self.assertEqual(self.client.get(url).data["display_name"], "")
        result = self.client.patch(url, {"display_name": "  Alice R  ", "id": other.id,
                                        "username": "changed", "is_staff": True}, format="json")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["username"], "alice")
        self.assertFalse(result.data["is_staff"])
        self.assertEqual(self.client.get("/api/auth/me/").data["display_name"], "Alice R")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(url).data["display_name"], "")
        self.client.force_authenticate(user)
        for value in ["name\nline", "x" * 41, None]:
            self.assertEqual(self.client.patch(url, {"display_name": value}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"display_name": ""}, format="json").data["display_name"], "")
