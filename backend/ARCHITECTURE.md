# Transactions API

The URL configuration imports endpoint classes from `transactions/views.py`.
Keep that file as the public import surface when moving a view. Implement
endpoints under `transactions/api/` in the module for their feature.

| Module | Responsibility |
| --- | --- |
| `auth.py` and `profile.py` | Sessions, passwords and account management |
| `cards.py` | Account linking and card queries |
| `payments.py` | Transaction requests and dashboard summaries |
| `alerts.py` | Alerts and investigations |
| `integrations.py` | Exchange rates and chat |
| `filters.py` and `request.py` | Shared query parameters and request details |

Use `transactions/permissions.py` for access rules and card visibility.
See [API permissions](API_PERMISSIONS.md) for endpoint coverage.
Keep input validation in serializers and dashboard queries in
`transactions/dashboard.py`.

## Recording payments

The API passes validated manual payments to
`transactions.payments.record_manual_payment`. It resolves cards within
the owner's account. Creating a card or setting its initial home location
shares a database transaction with ingestion so a failure rolls back both
writes. When setup is unnecessary, ingestion controls its own transaction.

Notification processing lives in `transactions/notifications.py`.
Both paths use `transactions/ingest.py` for scoring and persistence.

## Tracing API failures

Copy the `X-Request-ID` response header and search for that value in the
application console. Django generates a fresh ID for each API request.
The `fraudlens.requests` entry records the route pattern, HTTP method,
status and elapsed milliseconds. Timing covers Django response creation
and excludes network transfer. HTTP 429 and requests taking at least
one second generate warnings. HTTP 5xx takes precedence and logs an error.

For unexpected production DRF failures, check `fraudlens.security` for
the same ID, view and exception class. Keep credentials, submitted values
and raw exception messages out of these logs. Audit events can include
internal account IDs. Restrict access accordingly.

## API rate limits

Apply migration 0012 before starting workers. PostgreSQL serializes updates
to each identity's rolling request history. SQLite development uses a
process-local cache. Expired PostgreSQL rows are removed in small batches
as requests arrive. All workers need the same secret key and rate settings.

DRF checks the general user or anonymous limit together with the endpoint
limit. See `.env.example` for defaults. Allowed requests consume capacity
even when subsequent input validation fails. Blocked requests return 429
with a `Retry-After` delay in seconds. The application limiter runs after
authentication and permission checks. Configure upstream limits separately
for invalid credentials, health checks and traffic reaching the server.

By default anonymous requests use the connection IP. Set
`DJANGO_TRUSTED_PROXY_COUNT` only when all connections go through a known
number of trusted proxies that reliably populate X-Forwarded-For and
direct access is blocked. Otherwise users behind a proxy may share a quota.

## Validation responses

Invalid list filters return HTTP 400 with a message in `detail`. Invalid
payment, notification or account fields return HTTP 400 with a list of
messages under each affected field. The mobile client reads both forms.

Card IDs must be positive signed 64-bit integers. Scores range from 0 to 1.
Minimum amounts accept up to ten integer digits and two decimal places.
Use `flagged=true` for alerted payments. False or omitted leaves the list
unfiltered. Alert ordering accepts `score`, `created_at` and `occurred_at`,
each optionally prefixed with a minus sign for descending order.

Supply both coordinates or omit both. Account numbers accept 4 to 32
ASCII digits. Send a string to preserve leading zeros.

## Dashboard and exchange rate performance

Dashboard summaries use a single grouped query over the caller's visible
payments. Django reads 256 groups per batch. The accumulator keeps native
INR totals while an INR-only result remains possible, plus USD equivalents
for mixed currencies. Each request reads current payment and alert data.

Only public quotes use the FX cache. Daily scoring quotes and latest display
quotes have separate keys. Concurrent requests within a worker share one
lookup per key. Workers can still refresh the same cold key concurrently.
Successful quotes are cached for one hour and failed lookups for five
minutes. Historical scoring uses stored snapshots without a provider call.

Set `BENCHMARK_READS=1` when running `transactions.test_query_efficiency`
to print median in-process request times. The test uses forced authentication
and local throttling. These measurements exclude network and production
authentication costs.

## Verification

For PostgreSQL, `DB_CONN_MAX_AGE` controls per-thread connection reuse.
Defaults are 60 seconds with individual DB variables and 600 seconds
with DATABASE_URL. Zero disables reuse. Budget a connection per active
WSGI thread per replica plus headroom for jobs and administration.
Connections are health checked on reuse. This does not impose a global
pool limit. Review actual connection pressure before adding a pooler.

Set `BENCHMARK_PLANS=1` and run `python backend/manage.py test transactions.test_scale`
on a disposable PostgreSQL test instance. It creates 100,000 synthetic
payments, analyzes their distribution and reports median execution times
and plan nodes for seven runs. Planner choices and timings vary with hardware.

From the repository root with the virtual environment active, run
`python backend/manage.py test transactions --noinput` using development
settings. Run concurrency checks against a disposable PostgreSQL instance.
