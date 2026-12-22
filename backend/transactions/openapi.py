"""OpenAPI v1. Derive field definitions from the same DRF serializers as the API."""
from functools import lru_cache
from http import HTTPStatus
import json

from django.http import JsonResponse, HttpResponse
from django.utils.html import escape
from django.views.decorators.http import require_safe
from rest_framework.schemas.openapi import AutoSchema

from . import serializers as api
from .api.alerts import ALERT_ORDERING
from .models import Alert, Transaction


def ref(name):
    return {"$ref": "#/components/schemas/" + name}


def array(items):
    return {"type": "array", "items": items}


def obj(**fields):
    return {"type": "object", "properties": fields, "required": list(fields)}


TEXT = {"type": "string"}
NUMBER = {"type": "number"}
INTEGER = {"type": "integer"}
BOOLEAN = {"type": "boolean"}
OPTIONAL_TEXT = dict(TEXT, nullable=True)
DATE = dict(TEXT, format="date")
IMAGE = dict(TEXT, format="binary")


def fields(serializer):
    schema = AutoSchema().map_serializer(serializer())

    def normalize(node):
        # DRF emits numeric bounds on decimal strings. Keep the wire format explicit.
        if node.get("format") == "decimal":
            for name in ("minimum", "maximum", "multipleOf"):
                node.pop(name, None)
            node["description"] = "Decimal amount with up to two fractional digits."
        for child in node.get("properties", {}).values():
            normalize(child)

    normalize(schema)
    return schema


def schemas():
    result = {name: fields(getattr(api, name + "Serializer")) for name in (
        "Register", "ChangePassword", "DeleteAccount", "LinkBankAccount", "TransactionCreate",
        "ProcessNotification", "InvestigationCreate", "RichieChat", "Card", "Transaction",
        "Alert", "Investigation",
    )}
    for name in ("TransactionCreate", "ProcessNotification"):
        result[name]["properties"]["amount"] = {"oneOf": [
            dict(TEXT, format="decimal", description="0.01 to 10000000.00"),
            dict(NUMBER, minimum=0.01, maximum=10000000, multipleOf=0.01),
        ]}
    result["Alert"]["properties"]["reasons"] = array({})
    result["Investigation"]["properties"]["analyst_name"] = OPTIONAL_TEXT
    result["Register"]["properties"]["username"]["minLength"] = 3
    result["LinkBankAccount"]["properties"]["account_number"]["pattern"] = "^[0-9]{4,32}$"
    result["RichieChat"]["properties"]["history"]["items"] = obj(sender=TEXT, text=TEXT)
    result.update(
        Login=obj(username=TEXT, password=dict(TEXT, format="password", writeOnly=True)),
        Token=obj(token=TEXT), Registered=obj(token=TEXT, username=TEXT),
        Detail=obj(detail=TEXT), Changed=obj(detail=TEXT, token=TEXT),
        Me=obj(id=INTEGER, username=TEXT, email=TEXT, is_staff=BOOLEAN,
               card_count=INTEGER, avatar_url=OPTIONAL_TEXT),
        Avatar=obj(message=TEXT, avatar_url=OPTIONAL_TEXT), Upload=obj(avatar=IMAGE),
        Health=obj(status=TEXT, service=TEXT, database=TEXT, ml_models=TEXT),
        Rates=obj(base=TEXT, source=TEXT, updated_at=TEXT, rates={"type": "object", "additionalProperties": NUMBER}),
        Reply=obj(sender=TEXT, reply=TEXT, timestamp=TEXT),
        Summary=obj(currency=TEXT, total_spend=NUMBER, transaction_count=INTEGER,
                    estimated_fx_count=INTEGER, alerts_by_status={"type": "object", "additionalProperties": INTEGER},
                    by_category=array(obj(category=TEXT, total=NUMBER, count=INTEGER)),
                    monthly=array(obj(month=TEXT, total=NUMBER, count=INTEGER))),
        Behavior=obj(card_id=INTEGER, card_label=TEXT, total_txns=INTEGER, graduation_phase=INTEGER,
                     is_model_trained=BOOLEAN, avg_amount=NUMBER, std_amount=NUMBER, min_amount=NUMBER,
                     max_amount=NUMBER, top_categories=array({}), frequent_merchants=array({}),
                     active_hours=array(INTEGER), active_days=array(INTEGER), last_trained_at=OPTIONAL_TEXT),
        Payment=obj(transaction=ref("Transaction"), alert_id=dict(INTEGER, nullable=True),
                    scoring=obj(score=dict(NUMBER, nullable=True), flagged=BOOLEAN,
                                threshold=dict(NUMBER, nullable=True), reasons=array({}))),
        Root=obj(cards=TEXT, transactions=TEXT, alerts=TEXT, investigations=TEXT),
        StandardError=obj(status=INTEGER, code=TEXT, detail=TEXT, request_id=TEXT, errors={"type": "object"}),
    )
    for name in ("Card", "Transaction", "Alert", "Investigation"):
        result[name + "Page"] = obj(count=INTEGER, next=OPTIONAL_TEXT, previous=OPTIONAL_TEXT,
                                    results=array(ref(name)))
    return result


@lru_cache(maxsize=1)
def specification():
    paths = {}

    def route(method, path, output, body=None, *, public=False, statuses=(200,), query=None, retry=False):
        parameters = []
        if "{id}" in path:
            parameters.append({"name": "id", "in": "path", "required": True, "schema": INTEGER})
        for name, schema in (query or {}).items():
            parameters.append({"name": name, "in": "query", "schema": schema})
        if retry:
            parameters.append({"name": "Idempotency-Key", "in": "header",
                               "schema": dict(TEXT, minLength=1, maxLength=128)})
        if output != "Health":
            parameters.append({"name": "X-Error-Format", "in": "header",
                               "schema": dict(TEXT, enum=["standard"])})
        responses = {}
        for status in statuses:
            content = {"image/*": {"schema": IMAGE}} if output == "Image" else {
                "application/json": {"schema": ref(output)}}
            responses[str(status)] = {"description": HTTPStatus(status).phrase, "content": content}
        if output != "Health":
            responses["default"] = {
                "description": "Error. Send X-Error-Format: standard for StandardError.",
                "content": {"application/json": {"schema": {"anyOf": [
                    ref("StandardError"), {"type": "object"}, array({})]}}},
            }
        operation = {
            "operationId": method + "_" + (path.strip("/").replace("/", "_").replace("{id}", "by_id") or "root"),
            "tags": [path.strip("/").split("/")[0] or "index"],
            "parameters": parameters, "responses": responses,
        }
        if public:
            operation["security"] = []
        if body:
            mime = "multipart/form-data" if body == "Upload" else "application/json"
            operation["requestBody"] = {"required": body != "DeleteAccount", "content": {mime: {"schema": ref(body)}}}
        paths.setdefault(path, {})[method] = operation

    route("get", "/", "Root")
    route("get", "/health/", "Health", public=True, statuses=(200, 503))
    route("get", "/exchange-rates/", "Rates", public=True)
    route("post", "/auth/login/", "Token", "Login", public=True)
    route("post", "/auth/register/", "Registered", "Register", public=True, statuses=(201,))
    route("post", "/auth/logout/", "Detail")
    route("post", "/auth/change-password/", "Changed", "ChangePassword")
    route("get", "/auth/me/", "Me")
    route("delete", "/auth/me/", "Detail", "DeleteAccount")
    route("get", "/auth/avatar/", "Image")
    route("post", "/auth/avatar/", "Avatar", "Upload")
    route("delete", "/auth/avatar/", "Avatar")
    route("post", "/accounts/link-bank/", "Card", "LinkBankAccount", statuses=(201,))
    route("post", "/chat/richie/", "Reply", "RichieChat")
    dates = dict(card=dict(INTEGER, minimum=1), date_from=DATE, date_to=DATE)
    route("get", "/summary/", "Summary", query=dates)
    filters = {
        "Transaction": dict(**dates, category=dict(TEXT, enum=Transaction.Category.values),
                            search=dict(TEXT, maxLength=100), min_amount=dict(NUMBER, minimum=0), flagged=BOOLEAN),
        "Alert": dict(card=dates["card"], min_score=dict(NUMBER, minimum=0, maximum=1),
                      status=dict(TEXT, enum=Alert.Status.values), ordering=dict(TEXT, enum=list(ALERT_ORDERING))),
    }
    for name in ("Card", "Transaction", "Alert", "Investigation"):
        path = "/" + name.lower() + "s/"
        route("get", path, name + "Page", query=dict(page=dict(INTEGER, minimum=1), **filters.get(name, {})))
        route("get", path + "{id}/", name)
    route("get", "/cards/{id}/behavior_profile/", "Behavior")
    route("post", "/transactions/", "Payment", "TransactionCreate", statuses=(201,))
    route("post", "/transactions/process_notification/", "Payment", "ProcessNotification",
          statuses=(200, 201), retry=True)
    route("post", "/alerts/{id}/investigate/", "Investigation", "InvestigationCreate", statuses=(201,))
    return {
        "openapi": "3.0.3", "info": {"title": "FraudLens API", "version": "1.0.0"},
        "servers": [{"url": "/api/v1"}, {"url": "/api"}], "paths": paths,
        "security": [{"Token": []}],
        "components": {"schemas": schemas(), "securitySchemes": {
            "Token": {"type": "apiKey", "in": "header", "name": "Authorization",
                      "description": "Token followed by a space and your session token."}}},
    }


@require_safe
def schema(request):
    return JsonResponse(specification())


@require_safe
def explorer(request):
    spec = specification()
    rows = []
    for path, actions in spec["paths"].items():
        for method, operation in actions.items():
            access = "Public" if operation.get("security") == [] else "Token"
            rows.append(f"<details><summary><b>{method.upper()}</b> {escape(path)} <small>{access}</small>"
                        f"</summary><pre>{escape(json.dumps(operation, indent=2))}</pre></details>")
    types = [f'<details><summary>{name}</summary><pre>{escape(json.dumps(value, indent=2))}</pre></details>'
             for name, value in spec["components"]["schemas"].items()]
    return HttpResponse("""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>FraudLens API</title>
    <style>body{background:#091329;color:#def;font:16px/1.6 system-ui;margin:4vh auto;max-width:900px;padding:1em}
    a,b,h1{color:#70efd5}summary{cursor:pointer;padding:.7em;overflow-wrap:anywhere}small{float:right;color:#ffc28d}
    details{background:#112541;margin:.4em 0;border-radius:10px}pre{padding:1em;overflow:auto}
    input{width:100%;box-sizing:border-box;padding:1em;border-radius:8px}</style>
    <h1>FraudLens / v1</h1><a href="../openapi.json">OpenAPI JSON</a> · Base path <code>/api/v1/</code>
    <p>Send Authorization: Token &lt;token&gt; for protected operations. Expand a row to inspect its contract.</p>
    <input aria-label="Filter operations and schemas" placeholder="Search by method, path or schema">
    <h2>Operations</h2>""" + "".join(rows) + "<h2>Schemas</h2>" + "".join(types) + """
    <script>document.querySelector('input').oninput = function(){
      for(const row of document.querySelectorAll('details'))
        row.hidden = !row.firstChild.textContent.toLowerCase().includes(this.value.toLowerCase().trim());
    }</script></html>""")
