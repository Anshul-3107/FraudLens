<div align="center">

<img src="docs/fraudlens.svg" alt="FraudLens — Spot unusual payments. See what raised the alert." width="100%">

**[Quick start](#quick-start) · [Payment walkthrough](#follow-a-payment) · [Benchmarks](#local-benchmarks) · [API reference](backend/API.md) · [Operations](backend/OPERATIONS.md)**

</div>

# FraudLens

FraudLens is an Android-first app for reviewing suspicious payments. It captures supported UPI notifications or accepts a manual entry, scores each payment against spending patterns, and shows the reasons behind an alert. You can review the evidence, record a verdict, and revisit the investigation later.

| 📱 Capture | 🔎 Explain | 🧾 Review |
| --- | --- | --- |
| Flutter app with Android notification access and a pending payment queue | XGBoost and Isolation Forest scoring with transaction history and card-level context | Spending summaries, alert filters and a record of each decision |

## Follow a payment

Imagine a ₹4,500 grocery purchase on a card that usually sees ₹500 purchases. How unusual is it, and what should happen if the phone loses connectivity right after submitting it?

```mermaid
flowchart LR
    A[Android notification] --> B[Pending queue]
    B --> C[Notification API]
    D[Manual entry] --> E[Payment API]
    C --> F[Card history + scoring]
    E --> F
    F --> G[(PostgreSQL)]
    G --> H[Spending dashboard]
    G --> I[Flagged payments]
    I --> J[Investigation]
    style F fill:#113650,color:#a1ffe6,stroke:#52d5bd
    style I fill:#442a2a,color:#ffd6b3,stroke:#ffac71
```

1. **Capture once.** The notification endpoint accepts an `Idempotency-Key`. Retrying the same event with the same key retrieves the original transaction. Changing the payment under that key returns HTTP 409.
2. **Check the context.** The scorer compares the payment with earlier activity. The response includes a score, threshold, reasons and an alert ID when flagged.
3. **Make a decision.** A reviewer can mark the alert as confirmed fraud, a false positive, or needing more information. The verdict and alert status update together.

> A risk score is a signal for review. FraudLens does not block payments, freeze cards, or file disputes with a bank. Real-world accuracy still needs validation.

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
<summary><strong>What the verification covered</strong></summary>

- All 230 backend tests passed on PostgreSQL, including a query plan check with 100,000 synthetic payments. SQLite passed 226 with four PostgreSQL-specific skips.
- Historical replay compared 244 rows against 11,689 prior events with zero maximum raw score difference. This measures prediction consistency.
- A recovery drill restored synthetic data into a fresh PostgreSQL database and checked the payment, card, alert and migration state.
- The deployment rehearsal checked startup, restart, health, static files, cache access and stored payment counts.

See [deployment and recovery instructions](backend/OPERATIONS.md) and the [model regression workflow](.github/workflows/model-regression.yml).

</details>

## Quick start

Use a test account and synthetic payments. The commands below use PowerShell, Python 3.11, Flutter and an Android emulator. Start in a fresh checkout with no DATABASE_URL set in the shell or backend/.env. The default scoring artifacts are included, so you can run inference without training a model.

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

In a second terminal, run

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

The emulator uses `10.0.2.2:8000` to reach the host. Verify the selected server before entering data. Without the emulator flag the app defaults to its configured hosted server. Start with manual entry if you prefer to keep notification access off.

## Explore the code

| Area | Start here |
| --- | --- |
| Mobile | [Screens](mobile/lib/screens/) · [State](mobile/lib/providers/) · [API clients](mobile/lib/services/) · [Android integration](mobile/android/app/src/main/kotlin/com/fraudlens/fraudlens/) |
| Backend | [Architecture](backend/ARCHITECTURE.md) · [Endpoints](backend/transactions/api/) · [Access rules](backend/API_PERMISSIONS.md) |
| Scoring | [Inference](backend/transactions/ml_service.py) · [Feature and model code](ml/src/) · [Artifacts](ml/artifacts/) |
| Operations | [Configuration](backend/.env.example) · [Health monitoring](backend/health_monitor.py) · [Backup and recovery](backend/OPERATIONS.md) |

## Data and privacy

Payment notifications can contain financial information. Enable Android notification access only if you want automatic capture. When Gemini chat is configured, the backend sends conversation content and account context, including recent transactions and alerts, to the provider. Keep tokens, database backups, personal models and real payment data out of Git.

Use the [production checklist](backend/OPERATIONS.md) before connecting a public server. The versioned API lives at `/api/v1/`. Existing mobile clients can continue using `/api/`.
