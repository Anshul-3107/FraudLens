# FraudLens HTTP API v1

Open [the searchable local reference](http://127.0.0.1:8000/api/v1/docs/)
with Django running. Download [OpenAPI 3.0.3](http://127.0.0.1:8000/api/v1/openapi.json)
for client tooling. Both documents use local resources and require no login.
The reference is read-only. It never asks for a session token.

Use `/api/v1/` on servers running this release. Existing clients can keep
using `/api/`. Both prefixes reach the same handlers without redirects,
share credentials, quotas and notification receipts, and generate links
under the prefix used for the request. The mobile app uses the original
prefix so it can still connect to older deployments.

Keep trailing slashes. Send JSON except for avatar uploads. Use HTTPS
outside local development. For protected requests send
`Authorization: Token <token>`. A login or password change replaces the
previous token. Logout revokes it. Token lifetime defaults to 30 days.

## Quick check in PowerShell

With the development server running and a test account available, run
these commands. Login rotates the test account's token.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
Invoke-RestMethod "$base/health/"
$account = Get-Credential
$body = @{ username = $account.UserName; password = $account.GetNetworkCredential().Password } | ConvertTo-Json
$session = Invoke-RestMethod "$base/auth/login/" -Method Post -ContentType 'application/json' -Body $body
$headers = @{ Authorization = "Token $($session.token)" }
Invoke-RestMethod "$base/summary/" -Headers $headers
Invoke-RestMethod "$base/auth/logout/" -Method Post -Headers $headers
```

## Routes

Paths below are relative to the base prefix. Success returns 200 unless
specified. Replace `{id}` with a record ID visible to the caller.

### Public

| Method | Path | Request and result |
|---|---|---|
| GET | `health/` | Database and ML readiness. A degraded service returns 503. |
| GET | `exchange-rates/` | USD base, rates, source and update timestamp. Check for fallback rates. |
| POST | `auth/register/` | Send username, password and optional email. Returns 201 with username and token. |
| POST | `auth/login/` | Send username and password. Returns a token. |

### Signed-in account

| Method | Path | Request and result |
|---|---|---|
| GET | Base prefix | Links to cards, transactions, alerts and investigations |
| POST | `auth/logout/` | Ends the session |
| GET | `auth/me/` | Account fields, card count and nullable avatar URL |
| PATCH | `auth/me/` | Set your own `display_name` (up to 40 characters). Send an empty string to show your username again. Returns the updated profile. |
| DELETE | `auth/me/` | Permanently deletes the account. Send password for password-based accounts. |
| POST | `auth/change-password/` | Send current_password and new_password. Save the returned token. |
| GET, POST, DELETE | `auth/avatar/` | Read image bytes, upload multipart field avatar or remove the image. PNG, JPEG, WebP or GIF up to 10 MiB and 8192 pixels per side. |
| POST | `chat/richie/` | Send message up to 1,000 characters and optional history of up to 12 sender/text objects. Returns reply, sender and timestamp. |

### Payments and investigations

| Method | Path | Request and result |
|---|---|---|
| GET | `cards/`, `cards/{id}/` | Card list or detail |
| GET | `cards/{id}/behavior_profile/` | Spending statistics and personalized model status |
| GET | `transactions/`, `transactions/{id}/` | Payment list or detail |
| POST | `transactions/` | Score a manual payment. Returns 201. |
| POST | `transactions/process_notification/` | Record a notification. Returns 201 on creation or 200 on replay. |
| GET | `summary/` | Currency, total_spend, transaction_count, alerts_by_status, estimated_fx_count, by_category and monthly |
| GET | `alerts/`, `alerts/{id}/` | Alert list or detail with latest verdict |
| POST | `alerts/{id}/investigate/` | Send verdict and optional notes up to 2,000 characters. Returns 201 with the investigation. |
| GET | `investigations/`, `investigations/{id}/` | Review history or individual investigation |

Lists return `count`, `next`, `previous` and `results`. Follow the returned
links for pages of 50 records. Payments and summary accept `card`,
`date_from` and `date_to` with inclusive YYYY-MM-DD dates. Payments also
accept `category`, merchant `search`, `min_amount` and `flagged=true`.
Alerts accept `card`, `min_score` from 0 to 1, `status` (open, in_review,
resolved) and `ordering` (score, created_at, occurred_at). Prefix ordering
with a minus sign for descending order.

Use `confirmed_fraud` or `false_positive` to resolve an alert and
`needs_info` to put it in review. See [access rules](API_PERMISSIONS.md)
for cross-account permissions.

## Payment example

Send this JSON to `POST transactions/` on a test account. Replace the
card ID with one you own and use a unique reference for each payment.

```json
{
  "card": 42,
  "occurred_at": "2026-12-22T09:00:00Z",
  "merchant": "Example Market",
  "category": "grocery_pos",
  "amount": "125.50",
  "currency": "INR",
  "trans_ref": "example-purchase-001"
}
```

The required fields are occurred_at, merchant, category and amount.
Amounts range from 0.01 to 10000000.00 with up to two decimal places.
Send currency explicitly. If providing coordinates, include both
merch_lat and merch_long. The response includes `transaction`, `scoring`
and a nullable `alert_id`. Duplicate manual references return 400.

For notifications, amount is required. Include merchant, occurred_at,
currency, bank_name, last4 and txn_type (sent or received) when available.
Send one unique `Idempotency-Key` of 1–128 characters per event. Reuse
the same key and payload after a timeout. A matching replay returns the
original transaction with `scoring.is_duplicate_enriched` set to true.
Reusing the key for another payment returns 409.

## Errors and upgrades

Read `detail`, field-specific errors or `non_field_errors` for validation
failures. Avatar errors can use `error`. A 401 indicates missing or invalid
credentials, 403 insufficient permissions and 404 a missing or hidden
record. A summary can return 422 for an unsupported conversion. On 429,
wait the number of seconds in `Retry-After`. Include the `X-Request-ID`
response header when reporting failures. Never include the token.

### Standard errors

Send `X-Error-Format: standard` to opt into a common envelope on DRF
endpoint failures. Without the header, existing response bodies are unchanged.
Authentication and retry headers remain available in both formats. The
health endpoint, routing errors and upstream failures have separate formats.

```json
{
  "status": 400,
  "code": "BAD_REQUEST",
  "detail": "Bad Request",
  "request_id": "cefb9c96738a42b49bfa8b2ca8c82f86",
  "errors": {"merchant": ["This field is required."]}
}
```

### Compatibility and retirement policy

Within v1, clients should tolerate new optional fields and endpoints.
Removing or renaming fields, changing their types, requiring new inputs
or changing the meaning of a successful response requires a new major
version. Keep the original prefix pinned to v1. Before retiring a route,
publish its replacement, migration example and retirement date in this
guide and the release notes. Mark the operation deprecated in OpenAPI and
publish a Sunset header. Verify supported mobile releases have migrated
before removal. No v1 retirement is scheduled.
