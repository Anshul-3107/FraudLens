# Advanced model readiness review

December 22, 2026. Keep the advanced model in staging shadow mode. The current ensemble continues to make alert decisions.

## Reproduce the local check

From the repository root with the existing backend environment and model files, run

```powershell
.venv/Scripts/python.exe -B backend/readiness_probe.py --output ml/artifacts/advanced_experiment/readiness.json
```

The probe creates a disposable SQLite database and a synthetic card with 2,000 historical rows. It submits 24 baseline payments, 24 with shadow scoring, and 40 with shadow scoring from four threads. The initial rows bypass profile updates. The probe checks the 88 new payments before duplicate and recovery tests. It exits nonzero on a failed correctness check. The JSON records SHA-256 hashes of the model, threshold and calibration files for comparison between runs.

| Measure | [Before](artifacts/advanced_experiment/readiness_before.json) | [Latest run](artifacts/advanced_experiment/readiness.json) |
|---|---:|---:|
| Payments stored | 88 | 88 |
| Profile increments | 81 | 88 |
| Successful shadow comparisons | 29 | 64 |
| Baseline p95, ms | 74.14 | 141.27 |
| Shadow p95, ms | 133.35 | 127.24 |
| Four-thread shadow p95, ms | 489.85 | 363.53 |

Both reruns passed the profile and comparison counts. Four-thread p95 reached 712 ms in the first rerun. These short, in-process API tests show substantial timing variation. The latest process peaked at 355.58 MiB. Measure latency and memory again under sustained load with deployment workers.

Profile updates now share the payment and alert transaction. A failed profile write rolls back both. Scoring still precedes the write, so simultaneous requests can see the same prior history. Shadow comparisons retain the original history in memory until processing finishes. Test memory pressure with long histories and queue saturation.

Four simultaneous submissions with the same reference stored one payment and returned one 201 and three 400s. Missing and corrupt candidate copies were rejected. An injected candidate failure and disabling shadow scoring both preserved HTTP 201. Removing the baseline from the configured path produced health status 503 and restoring the path returned 200. Health alone does not establish shadow availability.

The backend suite passed 153 tests, including mocked FX cache, outage, replay and API checks. Historical replay matched raw predictions on 244 rows. The ML suite passed 20 tests. The probe used USD, had no personal model or outcome labels, and recorded 64 drift events using a local reference. It cannot establish fraud detection quality or live FX reliability.

## Engineering follow-up

The local scoring path now uses the global score for all alert decisions. Personal anomaly scores and maturity phases remain diagnostic. This changes decisions for some established cards. Compare alert volume and outcomes against the old blend on representative labeled transactions before release.

Release `2026-12-22.1` pins the ensemble, standalone and advanced model files and their configuration in [artifact_release.py](../backend/transactions/artifact_release.py). The loaders verify SHA-256 before deserialization. JSON uses LF for comparison across Git checkouts. Probe reports also include raw file hashes, which can differ for CRLF text. Review new artifacts and update the pins and release ID together, then restart workers to clear cached bundles. Roll back the code and artifacts together. These checks rely on a trusted code release and exclude dynamic per-card models.

With currency normalization enabled, interrupted or invalid event-date quotes use a recorded benchmark fallback. Cache failures are logged. Invalid stored conversion rates are excluded from replay. The display endpoint rejects incomplete live quotes and retries fallback data after five minutes. Benchmark rates are estimates. The checks used mocked provider responses.

### Load and stress evidence

Each isolated run added 48 sequential requests before its parallel phase. Rates and p95 below cover the parallel phase only. These measurements include Django and local SQLite on one synthetic card. They exclude network and production worker overhead.

| Run | Accepted | Shadow comparisons including sequential shadow | Requests/s | p95 ms |
|---|---:|---:|---:|---:|
| [4 threads, one shadow worker](artifacts/advanced_experiment/load_4_before.json) | 800/800 | 645/824 | 12.10 | 562 |
| [4 threads, two shadow workers](artifacts/advanced_experiment/load_4.json) | 800/800 | 824/824 | 11.05 | 535 |
| [12 threads, lock diagnostics](artifacts/advanced_experiment/load_12_diagnostic.json) | 357/360 | 381/381 | 10.87 | 3412 |
| [12 threads, staging WAL and 10 s timeout](artifacts/advanced_experiment/load_12.json) | 360/360 | 384/384 | 7.22 | 1949 |
| [4 threads, final staging configuration](artifacts/advanced_experiment/load_4_final.json) | 800/800 | 824/824 | 7.38 | 777 |

The two workers share a 32-job limit. Queue saturation can still skip comparisons. Three SQLITE_BUSY errors occurred during the diagnostic run. The repeat stored all 408 payments and all 408 profile updates. The final four-thread run lasted 108.47 seconds in its parallel phase. It recorded all 848 profile updates, with lower throughput than the earlier four-thread run. Capacity remains a risk. The updated backend suite passed 160 tests and the ML suite passed 20.

### Local PostgreSQL run

From the repository root in PowerShell, use the installed PostgreSQL 17 binaries to start a temporary cluster on a separate loopback port. The probe generates a single-use password, stops the cluster and removes its files on normal exit. It leaves the installed service alone.

```powershell
.venv/Scripts/python.exe -B backend/readiness_probe.py --pg-bin "C:/Program Files/PostgreSQL/17/bin" --parallel-count 360 --workers 12 --output ml/artifacts/advanced_experiment/load_postgres.json
```

PostgreSQL 17.12 stored all 408 payments and profile increments. The [two-worker run](artifacts/advanced_experiment/load_postgres_before.json) recorded 157 of 384 shadow comparisons. [Six workers](artifacts/advanced_experiment/load_postgres_six.json) recorded 179 and skipped 205 when the queue filled. Replacing the process lock with an atomic SQLite upsert for drift counters allowed six workers to finish all 384 comparisons at 11.2 payments/s. The 32-job limit remains in place. These are single-process staging measurements with in-memory caching, synthetic transactions and a separate SQLite drift store.

## Inference and release checks

The [optimized run](artifacts/advanced_experiment/load_optimized.json) stored 408 payments, 408 profile updates, 384 shadow scores and 384 drift observations. The worker queue now holds up to 128 snapshots of computed inputs and counters. It previously held up to 32 full histories. Feature extraction still reads earlier history for each request. It now computes the additional nine features before enqueueing, which moves some work into the request path.

The [paired inference check](artifacts/advanced_experiment/inference_comparison.json) compared the same advanced model with independent and shared Isolation Forest scores. After five warmups, 100 alternating pairs of single-row predictions on empty histories and USD amounts 6 through 105 matched exactly. Median inference went from 25.16 to 5.14 ms. This excludes history retrieval, baseline scoring, explanations and writes.

| Local PostgreSQL, 12 threads | Earlier | Optimized |
|---|---:|---:|
| Python process peak MiB | 387.94 | 367.80 |
| Parallel requests/s | 11.23 | 8.57 |
| Request p95 ms | 1472 | 3440 |

These runs occurred at different times. The slower end-to-end result warrants profiling under controlled load before deployment. The benchmark establishes no production speedup.

### Staging promotion rehearsal

The default remains the ensemble. In isolated staging only, set `FRAUDLENS_MODEL_MODE=ensemble`, `ML_NORMALIZE_CURRENCY=1`, `SHADOW_MODE_ENABLED=0`, `ADVANCED_SHADOW_ENABLED=0` and `ADVANCED_DECISIONS_ENABLED=1`. Restart all staging processes. The advanced raw score uses the 0.16 decision threshold. A failed candidate load degrades health and prevents the affected payment from being written. For rollback, set `ADVANCED_DECISIONS_ENABLED=0`, restart and check health before re-enabling shadow comparisons. Historical alerts retain the threshold used at creation.

The [regression tests](../backend/transactions/test_model_release.py) exercise both directions on identical inputs, including a USD 7 example that creates an alert only during promotion. They also verify rejection of invalid configurations, failure containment, exact restoration of the baseline and frozen raw and calibrated predictions. Run from the project root with the existing environment.

```powershell
.venv/Scripts/python.exe -B backend/manage.py test transactions.test_model_release transactions.test_artifact_release --noinput
```

### Docker verification

On December 22, 2026, the local Linux image passed [deployment verification](../verify_docker.py) with PostgreSQL 17 on a private Docker network. Gunicorn served healthy API, database and model status before and after the application container restarted. Django deployment checks, migrations, database cache read/write and static collection passed. The test containers and network were removed.

The [hosted workflow](https://github.com/Anshul-3107/FraudLens/actions/runs/51040002257) passed on verification branch commit b81aed3. The runner built the image, passed 36 tests with two opt-in skips, checked startup and restart, then stored 1,061 payments in a 20-second load test. The local image passed all 166 backend tests with RUN_ADVANCED_REPLAY=1 and the existing dataset mounted read-only.

```powershell
docker build --tag fraudlens:verify .
docker pull postgres:17
.venv/Scripts/python.exe -B verify_docker.py
.venv/Scripts/python.exe -B verify_docker.py --seconds 120 --load-report docker-load.json
```

### Two-worker HTTP results

The load driver used eight clients, two Gunicorn workers with four threads each, a temporary PostgreSQL 17 database, a single synthetic card with 2,000 previous transactions, and a raised test-only throttle. The timed phase followed an application restart. Requests traversed loopback HTTP, authentication, scoring and database writes. The production-default ensemble used unconverted amounts. Currency normalization, shadow scoring and the advanced candidate still use detailed history. These measurements exclude public network latency.

| 120-second run | HTTP 201 | HTTP 500 | Successful requests/s | p50 / p95 / p99 ms |
|---|---:|---:|---:|---|
| [Original control](artifacts/advanced_experiment/docker_control.json) | 4,215 | 613 | 35.08 | 196 / 266 / 310 |
| [Updated scorer](artifacts/advanced_experiment/docker_optimized.json) | 7,040 | 0 | 58.61 | 130 / 219 / 252 |

The control exposed concurrent module initialization failures. The fix serializes initialization within each process and removes failed imports. PostgreSQL now returns one row of summary statistics for the default scorer. The deployment check compares those features with Python calculations at history and time-window boundaries. The updated run mounted the scorer read-only and recorded 3,517 and 3,523 successful requests by worker, 7,040 profile increments and 1,759 alerts. Latencies include failed requests in the control. The comparison combines both fixes and cannot isolate the contribution of either change.

## Before promotion

1. Include the candidate, calibration, source files and migrations in the release. Verify hashes against the reviewed artifacts. Provision a matching drift reference separately if monitoring is enabled. Local logs and personal models are excluded from the Docker context.
2. Validate recovery during active traffic and measure the normalized advanced path at expected traffic levels. The local load test started after restart.
3. Validate FX availability and fallback rates, labeled representative UPI payments, false alerts, missed fraud and calibration before changing alert decisions.
4. Rehearse rollback in staging. Set ADVANCED_SHADOW_ENABLED=0, restart all workers, verify baseline health and submit a test payment. Confirm no new advanced events appear. Preserve the previous ensemble artifacts and configuration together for rollback.
