import random

from django.contrib.auth import get_user_model
from django.urls import resolve
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from .models import Alert, Card, Transaction
from .openapi import specification
from .serializers import RegisterSerializer, TransactionCreateSerializer


class ContractTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="contract")
        self.client.force_authenticate(self.user)

    def test_all_documented_operations_resolve_and_references_exist(self):
        spec = self.client.get("/api/v1/openapi.json").json()
        self.assertEqual(spec["openapi"], "3.0.3")
        self.assertEqual(len(spec["paths"]), 22)
        self.assertNotIn("/accounts/link-bank/", spec["paths"])
        self.assertIn("patch", spec["paths"]["/auth/me/"])
        self.assertContains(self.client.get("/api/v1/docs/"), "FraudLens")
        ids = []
        for path, operations in spec["paths"].items():
            view = resolve("/api/v1" + path.replace("{id}", "1")).func
            for method, operation in operations.items():
                ids.append(operation["operationId"])
                if hasattr(view, "actions"):
                    self.assertIn(method, view.actions)
                elif hasattr(view, "cls"):
                    self.assertTrue(hasattr(view.cls, method), path)
        self.assertEqual(len(ids), len(set(ids)))

        def check(node):
            if isinstance(node, list):
                for child in node:
                    check(child)
            elif isinstance(node, dict):
                if "$ref" in node:
                    self.assertIn(node["$ref"].split("/")[-1], spec["components"]["schemas"])
                for child in node.values():
                    check(child)
        check(spec)

    def check_body(self, value, schema):
        if "$ref" in schema:
            schema = specification()["components"]["schemas"][schema["$ref"].split("/")[-1]]
        if value is None and schema.get("nullable"):
            return
        kind = schema.get("type")
        if kind:
            types = {"object": (dict,), "array": (list,), "number": (int, float),
                     "integer": (int,), "string": (str,), "boolean": (bool,)}
            self.assertIn(type(value), types[kind])
        if kind == "object":
            self.assertTrue(set(schema.get("required", [])) <= value.keys(), value)
            for key, child in schema.get("properties", {}).items():
                if key in value:
                    self.check_body(value[key], child)
        if kind == "array":
            for item in value:
                self.check_body(item, schema["items"])
        if "enum" in schema:
            self.assertIn(value, schema["enum"])

    def test_real_payment_and_read_responses_match_schema(self):
        payment = dict(merchant="Market", amount="35.00", category="grocery_pos",
                       occurred_at="2025-05-05T12:00:00Z", currency="USD")
        created = self.client.post("/api/v1/transactions/", payment, format="json")
        self.assertEqual(created.status_code, 201)
        self.check_body(created.json(), specification()["components"]["schemas"]["Payment"])
        txn = Transaction.objects.get()
        Alert.objects.get_or_create(transaction=txn, defaults=dict(score=.9, threshold=.5))
        for path in ["/", "/cards/", "/transactions/", "/alerts/", "/summary/", "/auth/me/",
                     "/cards/{id}/behavior_profile/"]:
            with self.subTest(path=path):
                result = self.client.get("/api/v1" + path.format(id=txn.card_id))
                self.assertEqual(result.status_code, 200)
                response = specification()["paths"][path]["get"]["responses"]["200"]
                self.check_body(result.json(), response["content"]["application/json"]["schema"])

    def test_standard_errors_are_opt_in(self):
        url = "/api/v1/transactions/"
        original = self.client.post(url, {}, format="json")
        self.assertIn("merchant", original.json())
        standard = self.client.post(url, {}, format="json", HTTP_X_ERROR_FORMAT="standard")
        self.assertEqual(standard.status_code, 400)
        self.assertEqual(standard.json()["errors"], original.json())
        self.assertEqual(standard.json()["request_id"], standard["X-Request-ID"])
        self.check_body(standard.json(), specification()["components"]["schemas"]["StandardError"])
        self.client.force_authenticate(None)
        denied = self.client.get(url, HTTP_X_ERROR_FORMAT="standard")
        self.assertEqual(denied.json()["code"], "UNAUTHORIZED")
        self.assertIn("WWW-Authenticate", denied)

    def test_generated_payment_boundaries(self):
        rng = random.Random(314159)
        for _ in range(250):
            lat, lon = rng.randint(-110, 110), rng.randint(-200, 200)
            cents = rng.choice([0, 1, 10**9, 10**9 + 1, rng.randint(1, 10**9)])
            data = dict(merchant="Cafe", category="food_dining", amount=f"{cents // 100}.{cents % 100:02}",
                        merch_lat=lat, merch_long=lon, occurred_at="2025-01-01T12:00:00Z")
            valid = abs(lat) <= 90 and abs(lon) <= 180 and 0 < cents <= 10**9
            self.assertEqual(TransactionCreateSerializer(data=data).is_valid(), valid, data)
        self.assertFalse(Card.objects.exists())

    def test_username_collision_after_validation(self):
        serializer = RegisterSerializer(data={"username": "newaccount", "password": "Rosewood-51-Moon"})
        serializer.is_valid(raise_exception=True)
        get_user_model().objects.create_user(username="newaccount")
        with self.assertRaises(ValidationError):
            serializer.save()
