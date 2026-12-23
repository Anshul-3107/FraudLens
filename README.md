<div align="center">
  <img src="docs/fraudlens.svg" width="100%" alt="FraudLens ? Understand what makes a payment unusual.">
  <p><strong><a href="#inside-the-app">App preview</a> ? <a href="#follow-a-payment">How it works</a> ? <a href="#quick-start">Quick start</a> ? <a href="#local-benchmarks">Benchmarks</a> ? <a href="backend/API.md">API guide</a></strong></p>
</div>

# FraudLens

**Would a ?4,500 grocery payment stand out if you usually spend ?500?** FraudLens helps you answer that question on Android. It compares payments with spending history, shows why a transaction drew attention and keeps a record of your review.

## Inside the app

<p align="center">
  <img src="docs/login.png" width="31%" alt="Light mode sign-in screen with the gold FraudLens shield">
  <img src="docs/dashboard.png" width="31%" alt="Dark dashboard with four sample payments and one awaiting review">
  <img src="docs/richie.png" width="31%" alt="Richie assistant offering to explain the latest alert">
</p>

<p align="center"><sub>Sign in ? Review spending ? Ask Richie &nbsp; / &nbsp; Flutter renders with sample data</sub></p>

| To do this | In the app |
| --- | --- |
| Check a purchase | Tap **Check Payment** or enable supported UPI notifications and bank SMS in **Payment Detection**. |
| Find a transaction | Tap the dashboard summary to open **Activity**. Filter the list, then open a payment to see its risk factors. |
| Investigate a warning | Open **Review** or **Alerts**, inspect the evidence and record a verdict. |
| Ask a follow-up | Tap the floating **Richie** button to ask about recent spending or an alert. Gemini configuration is optional. |

> [!IMPORTANT]
> FraudLens helps people review transactions. It cannot verify bank ownership, block a payment, freeze a card or file a dispute. An alert alone does not establish fraud.

## Follow a payment

```mermaid
flowchart LR
    A[UPI or bank SMS] --> B[Android event queue]
    B --> C[Django REST API]
    D[Manual entry] --> C
    C --> E[Risk scoring]
    E --> F[(PostgreSQL)]
    F --> G[Activity]
    F --> H[Alerts]
    H --> I[Investigation]
    style E fill:#332b20,color:#ffe3a9,stroke:#d4ad66
    style H fill:#40252b,color:#ffddd0,stroke:#d78d7b
```

1. **Capture.** Suppose the phone loses connectivity after submitting the ?4,500 payment. The notification API can replay the original result when the queue retries with the same `Idempotency-Key`. Reusing that key for a different payment returns HTTP 409.
2. **Score.** FraudLens uses XGBoost and Isolation Forest alongside spending history. The response includes a risk score, the decision threshold and reasons. A flagged payment also gets an alert ID.
3. **Review.** A large bill might be a monthly grocery run. The reviewer can mark an alert as a false positive, confirm fraud or request more information. The verdict and alert status update together.

## Quick start

Use a test account and synthetic payments. The commands below use PowerShell, Python 3.11, Flutter and an Android emulator. Start in a fresh checkout with no `DATABASE_URL` set in the shell or `backend/.env`. The default scoring artifacts are included, so you can run inference without training a model.

### 1. Start Django

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:FRAUDLENS_ENV = "development"
$env:DB_ENGINE = "sqlite"
$env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1,10.0.2.2"
.venv/Scripts/python.exe backend/manage.py migrate
.venv/Scripts/python.exe backend/manage.py runserver 127.0.0.1:8000
```

### 2. Check readiness

Open a second terminal at the repository root.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/
```

Look for `ok` in `status`, `database` and `ml_models`. The [API guide](backend/API.md) includes a login walkthrough and a sample payment.
Browse the [local API explorer](http://127.0.0.1:8000/api/v1/docs/) or import
the [OpenAPI document](http://127.0.0.1:8000/api/v1/openapi.json) into your client.

### 3. Launch the Android app

```powershell
Set-Location mobile
flutter pub get
flutter run --dart-define=USE_ANDROID_EMULATOR=true
```

The emulator uses `10.0.2.2:8000` to reach the host.

**Using a physical Android phone over USB?** With USB debugging enabled, run these commands from `mobile/` instead of the emulator command.

```powershell
adb reverse tcp:8000 tcp:8000
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

> [!NOTE]
> A plain `flutter run` defaults to the hosted Railway backend. Check your target before submitting test data. Manual entry works without notification or SMS access.

### Optional services

- **Richie** reads `GEMINI_API_KEY` from the backend environment. Set it in `backend/.env` locally or in the deployed service?s variables. Keep it out of Flutter and Git.
- **Monitoring** uses the [heartbeat dashboard](heartbeat/README.md). Browser checks require an open page. An external schedule can check the endpoint independently. A healthy response covers the database and ML models, but does not verify Gemini access.

## Local benchmarks

**3,130 payments recorded · 0 failed requests · 782 alerts** in a 60-second Docker test with eight concurrent clients and two Gunicorn workers.

| Measurement | Result |
| --- | ---: |
| Successful payment writes per second | 52.07 |
| Median latency | 148.76 ms |
| 95th percentile latency | 218.75 ms |
| 99th percentile latency | 266.92 ms |
| Dashboard peak Python allocations, 10,000 synthetic rows | 11.96 → 0.77 MiB |

The write test used PostgreSQL 17, one shared card with 2,000 prior payments, elevated test quotas and the working backend mounted in a prebuilt image. The dashboard measurement was a separate SQLite experiment. These results describe local workloads. Production latency and fraud detection accuracy require separate measurements.

<details>
<summary><strong>Historical test, replay and recovery results</strong></summary>

- All 230 backend tests passed on PostgreSQL, including a query plan check with 100,000 synthetic payments. SQLite passed 226 with four PostgreSQL-specific skips.
- Historical replay compared 244 rows against 11,689 prior events with zero maximum raw score difference. This measures prediction consistency.
- A recovery drill restored synthetic data into a fresh PostgreSQL database and checked the payment, card, alert and migration state.
- The deployment rehearsal checked startup, restart, health, static files, cache access and stored payment counts.

See [deployment and recovery instructions](backend/OPERATIONS.md) and the [model regression workflow](.github/workflows/model-regression.yml).

</details>

## Explore the code

| Area | Start here |
| --- | --- |
| Mobile | [Screens](mobile/lib/screens/) · [State](mobile/lib/providers/) · [API clients](mobile/lib/services/) · [Android integration](mobile/android/app/src/main/kotlin/com/fraudlens/fraudlens/) |
| Backend | [Architecture](backend/ARCHITECTURE.md) · [Endpoints](backend/transactions/api/) · [Access rules](backend/API_PERMISSIONS.md) |
| Scoring | [Inference](backend/transactions/ml_service.py) · [Feature and model code](ml/src/) · [Artifacts](ml/artifacts/) |
| Operations | [Configuration](backend/.env.example) · [Health monitoring](backend/health_monitor.py) · [Backup and recovery](backend/OPERATIONS.md) |

## Data and privacy

Payment notifications can contain financial information. Enable notification or SMS access only if you want automatic capture. When Gemini chat is configured, the backend sends conversation content and account context, including recent transactions and alerts, to the provider. Keep tokens, database backups, personal models and real payment data out of Git.

Use the [production checklist](backend/OPERATIONS.md) before connecting a public server. The versioned API lives at `/api/v1/`. Existing mobile clients can continue using `/api/`.
