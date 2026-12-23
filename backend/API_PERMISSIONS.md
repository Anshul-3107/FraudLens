# API access rules

These rules apply to both `/api/v1/` and `/api/`. See the [v1 API reference](API.md) for requests and responses. Django admin has its own permission checks.

| Action | Account owner | Staff working across accounts |
|---|---|---|
| Read cards, transaction history, alerts and investigations | Own records | All records, including unassigned cards |
| Read a card's behavior profile | Own cards | All cards |
| View summary totals | Own cards | All visible cards |
| Create a payment or capture a notification | Own cards | Own cards only |
| Submit a verdict on an alert | Own alerts | Requires both permissions below |
| Manage password, avatar and account | Self | Self only |

Staff who investigate alerts for other accounts need both `transactions.add_investigation` and `transactions.change_alert`. Assign them directly or through a Django group. A verdict creates an investigation and updates the alert in one transaction. The authenticated account is always the analyst. Granting these permissions to a nonstaff account does not expand its account scope.

`PATCH /api/auth/me/` changes only the signed-in user's display name.

`GET /api/auth/me/` counts only the signed-in user's cards. `GET /api/cards/{id}/behavior_profile/` returns default values for a missing profile without creating it.

## API responses

- Protected endpoints return 401 for a missing, revoked or expired API token.
- A record outside the caller's visible scope returns 404 on detail endpoints.
- A card outside the caller's own account returns the same 400 validation error as a missing card on payment creation.
- A staff reviewer who can read an alert but lacks either required permission receives 403 on a cross-account verdict.
- Private API responses, including errors, carry `Cache-Control: private, no-store`. Health and exchange-rate endpoints are public.

## Regression tests

Run from the repository root using the development settings and a test database.

```powershell
.venv/Scripts/python.exe -B backend/manage.py test transactions.test_api_permissions transactions.test_security_hardening --noinput
```
