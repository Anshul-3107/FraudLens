# FraudLens dataset compatibility baseline

Run from the repository root in PowerShell with the existing ML environment.

```powershell
.\ml\.venv\Scripts\python.exe -B .\ml\src\audit_compatibility.py
```

The audit reads local features.parquet and the global ensemble artifacts. It requires trusted local joblib files. It does no fitting or downloads. Results below describe this snapshot. The stored feature file contains extra columns including age and gender_male beyond the current build_features.py output. The audit selects only IDs, labels, split metadata and the 14 model inputs. Record the data and model versions together for future experiments.

## Data checks

| Split | Rows | Fraud | Cards | Median amount | 95th percentile |
|---|---:|---:|---:|---:|---:|
| Fit | 1,024,843 | 5,899 | 964 | 47.44 | 196.17 |
| Validation | 271,832 | 1,607 | 927 | 47.81 | 196.72 |
| Test | 555,719 | 2,145 | 924 | 47.29 | 193.05 |

No duplicate transaction IDs or nonfinite model inputs. Train ends before test begins. Only 16 of 924 test cards are unseen in the combined fit and validation periods. Benchmark new users separately before claiming cold-start performance.

## Global model at threshold 0.20

| Input change | Alerts | False positives | Missed fraud | Precision | Recall | Average precision |
|---|---:|---:|---:|---:|---:|---:|
| Original | 5,879 | 3,875 | 141 | 34.09% | 93.43% | 0.8589 |
| Amount x85 and recomputed log | 408,547 | 406,456 | 54 | 0.51% | 97.48% | 0.0839 |
| All distances set to 76 km | 5,974 | 3,965 | 136 | 33.63% | 93.66% | 0.8619 |
| First-transaction history defaults | 13,456 | 11,466 | 155 | 14.79% | 92.77% | 0.7103 |

Each experiment changes only the stated inputs and recomputes the isolation score. The multiplier illustrates a unit shift with relative behavior held fixed. It is neither an exchange-rate recommendation nor an estimate of UPI performance. The history scenario resets every row independently. Personal blending is excluded. Use validation data for tuning and reserve a fresh target-domain holdout for final evaluation.

## Decisions

1. Keep the existing card benchmark. Ingest stores currency and direction but passes neither to global scoring. History mixes raw amounts across currencies. Test consistent units across current and historical values, profile updates, training, and cost calculations before changing serving. Preserve original amounts. Evaluate a relative-only alternative on validation data.
2. Test device location and missing location separately from merchant distance. Check event timestamps for queued payments because the mobile notification request omits occurred_at. Measure category inference errors and separate incoming from outgoing payments.
3. Screen [UPI 2024](https://www.kaggle.com/datasets/skullagos5246/upi-transactions-2024-dataset) for INR and payment-type distributions. Verify license, generation process, label meaning and stable account IDs before use. [PaySim](https://github.com/EdgarLopezPhD/PaySim) can exercise mobile transfer scenarios separately. Reserve UPI 2024 for stress tests. PaySim remains unevaluated.
4. For target validation, collect consented, minimized records with pseudonymous account IDs, event time, currency, direction, capture source, inferred category, location availability and independently verified outcomes. Keep unknown outcomes unlabeled. Report precision, recall, false alerts per 10,000 and average precision by currency, direction and history depth on a later time window and on unseen accounts.

## UPI source screening

[Kaggle version 2](https://www.kaggle.com/datasets/skullagos5246/upi-transactions-2024-dataset/versions/2) is listed as CC0. Its author describes simulated payments with a 0.2% base rate for potential fraud flags. Use it for INR amount and category stress tests. Do not treat the flags as confirmed outcomes. No stable payer key is documented. Transaction IDs cannot reconstruct payer histories. Run the local audit with `.\\ml\\.venv\\Scripts\\python.exe -B .\\ml\\src\\audit_upi.py`.

### Local UPI results

The 250,000 rows contain 237,624 successes and 12,376 failures. All transaction IDs are unique. No missing fields, invalid amounts, invalid flags or timestamp inconsistencies were detected. There are 480 synthetic flags, including 21 failed payments. No stable account or merchant ID is present.

Among successes, the median is INR 628 and p95 is INR 4,680. Raw INR values exceed the card fit sample's numeric p99 (545.34) in 54.50% of successes. This measures input scale mismatch only. Amount alone ranks the synthetic flags at ROC-AUC 0.4948. This does not assess the ensemble or establish that flags are random.

Use successful payments for amount stress tests and isolate failures. Keep P2P separate from merchant purchases. Even recharge rows span all ten merchant categories, so avoid treating categories as verified merchant identities. Do not pool these flags with the card fraud labels or construct histories using demographic proxies.

## Currency experiment results

The global ensemble comparison used 555,719 card test transactions with 2,145 fraud labels. Thresholds are model-specific. The cost calculation assumes a USD 5 review cost and full loss for missed fraud. Personal blending is outside this experiment.

| Variant | Threshold | USD average precision | False positives | Missed fraud | Modeled USD cost | Cold FP | Cold FN | UPI proxy alert rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 0.20 | 0.8589 | 3,875 | 141 | 48,291.84 | 11,466 | 155 | 63.28% |
| A | 0.42 | 0.8446 | 4,566 | 135 | 52,024.06 | 7,928 | 173 | 10.61% |
| B | 0.38 | 0.7861 | 6,866 | 167 | 71,858.30 | 241,514 | 341 | 56.94% |
| C | 0.20 | 0.8589 | 3,875 | 141 | 48,291.84 | 11,466 | 155 | 12.70% |

Advance C to staging evaluation. It preserves the original USD model and relative features. A is worth comparing on actual first transactions at matched recall. B performed poorly with neutral history.

The scaled scenario multiplies current amounts by 85 and A and C divide by exactly 85. B excludes absolute amounts. The invariant results check unit handling only. Historical statistics were already in USD. For the proxy, successful UPI amounts were paired with sampled card features, neutral history and default distance. Alert fractions cannot establish fraud detection quality.

Before rollout, replay mixed currencies with event-time rates, including missing and stale rates, and rebuild personal statistics in consistent units. Compare against independently labeled target transactions. Keep the production threshold unchanged pending validation.

## Candidate C backend rollout

Apply migration 0009 before starting the updated backend. Leave ML_NORMALIZE_CURRENCY unset or 0 for legacy scoring. Enable it with 1 for a staging process using isolated data and restart all its workers. Roll back by setting it to 0 and restarting. Keep the migration and FX snapshots.

The ingestion boundary stores payment amounts in the submitted currency. Manual API calls without a currency default to USD in normalized mode because the existing Flutter form converts before sending. Notifications default to INR. For other clients, specify the actual currency. Internally score_transaction and compute_features expect the current amount in USD when enabled.

* New non-USD payments use Frankfurter rates by UTC event date, cached one hour. An unavailable, invalid or older-than-seven-day quote uses a static benchmark from transactions/fx.py. Failures are cached for five minutes. The saved scoring_fx captures the rate in local units per USD, source, and quote date when available. Monitor fallback warnings. The scoring path accepts USD, INR, EUR, GBP, AUD, CAD and JPY.
* The event date is the server receipt date when the client omits occurred_at. Client-side manual conversion cannot recover the original currency or rate. Saved snapshots are reused without a network call. Legacy notifications without quotes use fixed estimates. Simulated rows are USD. By default legacy INR-tagged upload and aa_sandbox rows are assumed to contain USD from Flutter. Set ML_LEGACY_UPLOAD_USD=0 if those rows actually contain INR. Audit mixed-origin uploads separately before enabling. Unsupported historical currencies are skipped.
* The normalized personal score uses the count, USD mean and active hours of strictly earlier supported transactions. The legacy stored statistics continue updating in raw units for rollback. Old personal model files are ignored when enabled. Personal training with the flag enabled uses the separate usd_v1 directory and usd_model_path. Until retrained, eligible cards use the early drift heuristic. Do not compare a blended personal score directly to global offline scores.
* Validate delayed notifications, missing quotes, fallback frequency and first-transaction alert rates with representative staging data before production. The synthetic unit test does not establish real-world accuracy.

## Cold-start follow-up

Run ml/src/audit_cold_start.py with the existing ML environment. It uses saved weights only. All 163 test transactions with fewer than 16 prior events on the 16 unseen cards are labeled fraud. This group cannot estimate false alarms.

For a separate enrollment simulation, reset history at each partition boundary and rebuild features on up to 16 events per card. For each model, select the highest threshold retaining C's validation recall (257/261). Test results on 14,691 events including 207 labeled frauds are in ml/artifacts/currency_experiment/cold_start.csv.

| Policy | False positives | Misses |
|---|---:|---:|
| C at 0.20 | 221 | 7 |
| A at 0.42 | 245 | 6 |
| A at 0.63079 | 151 | 8 |
| C at 0.53651 | 113 | 8 |
| A at 0.63079 for the first five payments then C at 0.20 | 159 | 7 |

The switch is exploratory and was evaluated after inspecting subgroup results. The simulation includes returning cardholders. The matched thresholds optimize alert counts at a recall target, not loss amounts. Compare missed amounts and obtain independent early-life labels before changing production thresholds.

## History-based threshold audit

Run ml/src/audit_thresholds.py using the ML environment. The script reads the saved global ensemble and writes ml/artifacts/currency_experiment/adaptive_thresholds.csv. It does not fit models or change serving thresholds. Run ml/src/test_audit_thresholds.py to check the cost calculation and sparse-group fallback.

For each scenario, select on validation data from 0.01 through 0.99 in steps of 0.01. Count the full missed amount plus a fee for every alert. Compare 0.20 with one pooled threshold and separate cutoffs for 0, 1-4, 5-15, 16-50, 51-100 and 101+ strictly prior events. Groups with fewer than 20 examples of either class use the pooled cutoff. This minimum is an experimental guardrail.

At USD 5 per review, all policies on the original test history returned 3,875 false alerts, 141 misses and USD 48,291.84 modeled cost. There were no 16-100 history examples on this test split. All 163 early events were fraud, and the other 555,556 had at least 101 prior events.

For simulated enrollment, rebuild history from the start of each partition and include up to 16 payments per card. The 14,691 test payments include 207 frauds.

| Validation policy | False alerts | Misses | Missed USD | Modeled total USD |
|---|---:|---:|---:|---:|
| Current 0.20 | 221 | 7 | 462.54 | 2,567.54 |
| Pooled 0.53 | 113 | 8 | 470.93 | 2,030.93 |
| By history 0.91 / 0.98 / 0.53 | 76 | 11 | 1,107.50 | 2,467.50 |

The pooled approach also minimized test cost for review fees of USD 1 and 10. At USD 20 the history-specific policy narrowly won. Keep 0.20 live. Evaluate 0.53 only in shadow for the first 16 events, with independent labeled early-life transactions before rollout. This reused synthetic benchmark does not validate UPI outcomes or personal score blending.

## Advanced feature experiment

Run ml/src/advanced_features.py to rebuild the local train-only feature cache after changes to features.parquet. Run ml/src/advanced_ablation.py check to validate alignment and score the saved baseline, then run the train command for nine single additions and one combined variant. The optional --variant argument selects one run. Use the same input snapshot for all runs. Results go under ml/artifacts/advanced_experiment.

History uses earlier timestamps for the same card, with inclusive lower window boundaries. Features are the seven-day mean, merchant share, log spending change (past day vs prior six-day daily mean), same-hour share, ten-minute count, amount divided by category mean after five prior observations, percentile with midpoint ties, days since merchant (-1 if unseen), and population coefficient of variation after five observations. Dollar denominators have a floor of one.

Keep the saved Isolation Forest fixed and add columns only to XGBoost. Compare validation average precision, threshold-specific misses and review costs against the saved baseline (AP 0.904366, cost USD 26,839.65). The validation split is reused for early stopping and threshold selection. Treat these results as screening evidence. Evaluate the chosen candidate separately before deployment.

## Advanced candidate decision

All ten saved feature schemas and reported metrics matched their JSON files. The combined model won on validation AP (0.98231) and validation cost (USD 13,066.22). The strongest single additions by AP were seven-day mean, spending acceleration and hour share. Single additions cannot establish which features are redundant in the combined model.

Run ml/src/evaluate_advanced.py to reproduce ml/artifacts/advanced_experiment/test_comparison.csv. Use the fixed validation cutoffs of 0.20 for baseline and 0.16 for combined. Prior-fraud labels are for reporting only.

| Test scenario | Baseline FP / FN | Combined FP / FN | Baseline cost USD | Combined cost USD |
|---|---:|---:|---:|---:|
| All 555,719 payments | 3,875 / 141 | 911 / 79 | 48,291.84 | 26,035.10 |
| No previous labeled fraud | 486 / 22 | 123 / 22 | 7,685.38 | 3,655.59 |
| Simulated enrollment through 16 payments | 221 / 7 | 191 / 8 | 2,567.54 | 2,420.93 |
| First simulated payment | 12 / 4 | 20 / 4 | 219.21 | 259.21 |

Advance the combined candidate to shadow evaluation only. The first simulated payment regressed, and the gain in fraud count came from cards with prior fraud. AP rose from 0.85890 to 0.96560 overall on the reused synthetic test split. Verify online feature parity and representative early-life outcomes before changing live decisions.

## Feature removal results

All ten saved candidates reproduced validation metrics with feature_removal.py check. The largest validation AP drops were from removing seven-day average (0.01227), spend acceleration (0.00771) or hour share (0.00677). Every single removal raised validation cost. Removing merchant recency improved validation AP by 0.00082 and removing ten-minute count by 0.00009. Differences are from separate fitted models and thresholds, not causal estimates.

Run evaluate_removal.py for the reference and validation leaders. Frozen-threshold results on the reused synthetic test split follow. Cost counts USD 5 per alert plus the missed amounts.

| Features | Threshold | AP | FP | FN | Cost USD | Median XGBoost ms |
|---|---:|---:|---:|---:|---:|---:|
| 23 combined | 0.16 | 0.96560 | 911 | 79 | 26,035.10 | 1.87 |
| 22 without merchant recency | 0.09 | 0.96740 | 1,017 | 65 | 26,675.89 | 1.98 |
| 17 compact | 0.23 | 0.96161 | 879 | 86 | 27,155.20 | 1.73 |

Timings cover 200 warmed single-row calls per model on one thread, excluding feature generation, Isolation Forest and Django. Keep the full model as the cost-based shadow candidate. Compact reduced simulated enrollment false positives from 191 to 151 with eight misses each. Validate this finding on independent enrollment data before introducing routing. No production change.

## Global calibration replay

Run ml/src/verify_calibration.py to reproduce the saved metrics and check per-payment decisions. The 23-feature model was frozen. Calibrators used June 21 through September 2020. October set costs and cutoffs using USD 5 per review and the full missed amount. November and December supplied 212,173 evaluation rows with 552 frauds. These periods come from a synthetic benchmark previously examined during model comparison.

Platt had the lowest Brier score (0.000360), log loss (0.001572) and ten-bin ECE (0.00008184). Beta was very close. Platt preserved average precision (0.956926). Ten-bin ECE is dominated by the lowest bin with 211,506 rows. Only 24 scores fell in the 30-40% bin and two were frauds. Do not assume accuracy throughout the score range.

For shadow comparison keep the raw combined-model cutoff at 0.16 and log Platt scores separately. Mapping that cutoff through Platt yielded about 0.045908 and reproduced every original decision. The October cost optimum of about 0.018035 produced exactly the same alerts as retuned raw scores at 0.054397. Relative to the original cutoff this caught eight additional frauds and added 237 false alerts. The USD 1,551.21 modeled saving comes from the changed operating point. These transformations apply only to the frozen combined global model. They have not been validated on live UPI transactions, the production baseline or personalized scores.

## Advanced global feature parity

The read-only entry point is transactions.advanced_service.score_advanced. Pass card, occurred_at (aware), amount_usd (already normalized), merchant, category and optional merch_lat and merch_long. The service converts timestamps to UTC and reconstructs the 23 inputs from one ordered history query. It reuses recorded FX rates and legacy fallbacks, then returns features, iso_score, raw and platt. It requires the local combined artifact, the matching Isolation Forest and calibration JSON. The normal scoring path still uses 14 features. No shadow hook, profile update or alert write is enabled by this entry point.

To reproduce from the project root in PowerShell with the development SQLite settings and local raw CSVs:

~~~powershell
$env:RUN_ADVANCED_REPLAY = "1"
.\.venv\Scripts\python.exe -B backend/manage.py test transactions.test_advanced_parity --noinput
~~~

The isolated test database held 11,689 events for five simulated cards. The 244 sampled events included 46 frauds. All 23 fields matched the independent batch builders at absolute and relative tolerance 1e-6. Isolation scores and raw and Platt predictions matched at absolute tolerance 1e-7, with zero maximum raw difference. Separate boundary tests cover equal timestamps, future events, card isolation, offsets, stored FX, empty history and inclusive time windows.

This checks implementation agreement on sampled histories. It does not validate target-domain accuracy or end-to-end API latency. Each request still scans the card's prior events. Local advanced artifacts must be provisioned wherever this service is evaluated.

## Advanced shadow evaluation

Staging uses a separate opt-in switch. The following PowerShell session compares the normalized ensemble and its existing personal blend with the advanced global model. Run from the repository root with local trusted model artifacts. The existing standalone shadow experiment must be disabled.

~~~powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings_staging"
$env:FRAUDLENS_ENV = "staging"
$env:FRAUDLENS_MODEL_MODE = "ensemble"
$env:ML_NORMALIZE_CURRENCY = "1"
$env:SHADOW_MODE_ENABLED = "0"
$env:ADVANCED_SHADOW_ENABLED = "1"
.\.venv\Scripts\python.exe backend/manage.py migrate --check
.\.venv\Scripts\python.exe backend/manage.py runserver 127.0.0.1:8001 --noreload
~~~

Use staging requests only. After stopping the server, run the following in the same session.

~~~powershell
.\.venv\Scripts\python.exe backend/manage.py advanced_shadow_report
~~~

Set ADVANCED_SHADOW_ENABLED to 0 and restart to stop comparisons. Close the PowerShell session to discard temporary settings. The staging migrations through 0009 have been applied locally. The ignored pre-migration backup is backend/db_staging.pre_advanced.sqlite3.

The optional worker starts after commit and reads the stored USD quote. Input mismatches, missing quotes and failures are separate events. Baseline decisions alone persist. The candidate uses raw >= 0.16. Platt is recorded separately. Compare global_disagreement against the global score and disagreement against the final baseline including personal blending. No transaction IDs, merchant, amounts, coordinates, or raw features are logged. The report includes retained files under backend/logs/advanced_shadow across runs. Use a fresh log directory when changing models. Only simulated rows with known labels contribute to Brier scores. Unlabeled disagreements do not establish fraud accuracy.

One background thread per process accepts up to 32 outstanding jobs. Excess work is dropped with a warning outside the JSON report. Restarts can lose work. The baseline timer includes personal evaluation and explanations. Candidate time includes fetching history and global scoring, with queue delay listed separately. The worker shares database and CPU capacity with the API.

An isolated 12-event smoke run yielded 12 comparisons, three baseline alerts and two additional candidate flags. Only three alerts persisted. These were unlabeled synthetic examples, not accuracy or load benchmarks.

## Advanced TreeSHAP explanations

score_advanced returns up to three eligible positive factors with a minimum group contribution of 0.1. Each of the 23 features and the Isolation Forest score belongs to exactly one group. Impact is a contribution to the raw global log-odds. It cannot be read as a percentage or a contribution to the personal blend. Platt calibration is separate. Text uses USD reference values, UTC hours and prior payments only. The formatter omits unavailable history comparisons and default distances.

Shadow scoring explains candidate flags only. Retained explanation fields are factor keys, elapsed time and error type if any. The summary command reports factor frequencies, explanation errors and p95 time separately from prediction latency. Flutter can render the nine new factors. Production alerts still use existing explanations.

The 244-event replay checked that the sum of all SHAP values including bias matches each model margin. The highest scoring event also passed the selected-factor impact check. Run the parity test with RUN_ADVANCED_REPLAY=1 to include this artifact-dependent verification.

## Personal scoring experiment

ml/src/personal_experiment.py check verifies the cached global scores and prints the reference policies. The train command fits one frozen 100-tree Isolation Forest per eligible card per variant. It saves summaries and pooled calibration parameters under ml/artifacts/personal_experiment. It does not write Django personal model files. Resume checkpoints are per completed variant. Use unchanged inputs when resuming.

There are 908 eligible cards and 16 with no training history. All eligible cards have at least 200 prior payments. Last-20, last-50 and last-100 variants truncate the forest fitting rows, while the underlying features still use all earlier events. This measures the effect of fitting size on mature histories. It cannot settle an enrollment minimum. The exclude_known variant removes pre-split labeled fraud from fitting only. Historical features still include those events. The dataset lacks investigation timestamps, so this is an optimistic sensitivity check.

The backend policy replay assumes all eligible cards have a trained model. Full-history personal scores use the existing linear normalization and graduation weights for the legacy comparisons. Each alternative calibrates personal anomalies across eligible cards through September. The dynamic blend uses up to 25% personal influence weighted by history size and global uncertainty. A fixed 10% blend controls for that choice. The per-card 99th percentile boost uses only earlier calibration scores and requires 100 observations. All new weights are experimental. Choose alert thresholds in October and report November and December metrics separately from the full benchmark. These same synthetic periods have already been explored. Evaluate independent labeled deployment data before changing serving.

### Personal experiment findings

Run ml/src/verify_personal.py to check 17 policies against their saved summaries, the global model fingerprint, eligible counts and precision/recall arithmetic. It recomputes the global-only policies. Individual forest predictions were not saved, so the aggregate checks cannot independently reproduce the blended decisions.

November and December had 212,173 transactions including 552 frauds. Under the original model and 0.20 threshold, the simulated current blend gave 68,222 false positives and 8 misses versus 1,393 false positives and 26 misses without personalization. The experiment assumes a trained forest for every eligible card. Retuning the blend reduced false positives to 880 but missed 89 frauds. The existing mature-card weight of 70% is unsupported by this replay.

| Policy | Cutoff | False positives | Misses | Modeled USD cost |
|---|---:|---:|---:|---:|
| Advanced global Platt | 0.018035 | 498 | 15 | 7,092.74 |
| Full dynamic blend | 0.027285 | 394 | 16 | 6,589.45 |
| Advanced global at the full dynamic cutoff | 0.027285 | 383 | 16 | 6,534.45 |
| Last 100 dynamic blend | 0.021978 | 438 | 16 | 6,809.45 |
| Advanced global at the last 100 cutoff | 0.021978 | 438 | 16 | 6,809.45 |

The same-cutoff comparisons are post-hoc diagnostics on different score scales. Matching totals do not establish identical decisions. Do not transfer these cutoffs to production. The last 100 dynamic variant had the best AP (0.957087 vs 0.956926 global) and Brier score (0.00035782 vs 0.00035996 global). This small difference needs independent validation. The full personal forest's normalized Brier score fell from 0.074535 to 0.002260 after calibration, still weaker than the advanced global score. Excluding labeled fraud from fitting did not lower dynamic cost (USD 6,624.45). Keep the advanced global model as the shadow reference and evaluate personal signals separately. Retain per-event paired predictions for future matched-recall and uncertainty analysis on fresh data.

## Independent personal evidence in advanced scoring

score_advanced exposes fraud_probability as the Platt-transformed global score. The raw global threshold remains 0.16 to preserve the validated decision boundary. Neither that decision nor the global SHAP reasons use the separate personal_evidence object. An available personal result includes an anomaly score, the forest's own boundary and an unusual flag. These are anomaly diagnostics, not probabilities. Missing, invalid, unregistered, insufficient-history, incompatible and future-history cases do not contribute a score. Shadow logs include only the personal availability status, unusual flag and timing. Older logs are counted as not_recorded.

The optional staging command prepare_personal_evidence uses at most 100 eligible prior USD transactions per registered card with a minimum of 20. It keeps the legacy artifacts and profile tables unchanged. A 3% contamination setting determines the per-card anomaly boundary and does not estimate the fraud rate. This window is an experimental choice. Rows labeled fraudulent or confirmed before the cutoff are excluded as fitting examples, but remain part of historical features. The last included timestamp must precede the scored event. Simulated historical labels are assumed available at the cutoff.

From the repository root in a separate PowerShell session:

~~~powershell
$env:FRAUDLENS_ENV = "staging"
$env:ML_NORMALIZE_CURRENCY = "1"
$env:FRAUDLENS_MODEL_MODE = "ensemble"
$env:SHADOW_MODE_ENABLED = "0"
.\.venv\Scripts\python.exe -B backend/manage.py prepare_personal_evidence --settings=config.settings_staging --before 2020-06-21T12:14:25Z --fit
~~~

Omit --fit for a read-only eligibility count. Files are published atomically under ML_PERSONAL_DIR/evidence_usd_v1. The cutoff matches the start of this project's simulated test data. Keep these artifacts isolated from real customer data. The staging service never reads legacy model paths for this signal. The existing baseline remains responsible for stored alerts.

### Staging replay of saved personal evidence models

Run verify_personal_evidence with the normalized staging settings. The optional --output path saves aggregate JSON. All 99 files matched the expected card, owner, USD version, cutoff, 100 fitting rows, 13 input columns and 100 trees. For one later event on each card, the Django service matched the batch global decision, raw and calibrated scores and personal anomaly result. Seven additional labeled payments had no pre-cutoff history. The global path flagged all seven without personal evidence.

Across 64,418 labeled simulated events, the advanced global path flagged 279 of 290 frauds and 110 legitimate payments. Among 64,411 covered events, 2,862 were personal outliers. Adding every outlier to the alert queue would catch one additional fraud and create 2,601 additional false alerts. During November and December the covered subset had zero additional detections and 1,052 additional false alerts. Preserve the independent evidence design. These event labels and distributions come from the staging simulator. They do not establish live UPI effectiveness.

## Drift monitoring for the advanced staging model

Use the advanced shadow PowerShell settings above. The monitor runs in the staging worker after successful paired scoring. ADVANCED_DRIFT_ENABLED defaults to 1 in staging only. Set it to 0 to disable collection and restart workers. Production has no drift hook active. There is no background daemon or automatic model replacement.

~~~powershell
.\.venv\Scripts\python.exe backend/manage.py advanced_drift --build-reference --output ml/artifacts/advanced_experiment/drift_replay.json
.\.venv\Scripts\python.exe backend/manage.py advanced_drift --days 7 --population other
.\.venv\Scripts\python.exe backend/manage.py advanced_drift --days 30 --population simulated
.\.venv\Scripts\python.exe backend/manage.py advanced_shadow_report
~~~

Build the reference once per model using trusted local artifacts and the historical staging database. It is already built in this workspace. The command uses simulated events from 2020-06-21 12:14:25 UTC through September as reference and November through December as a separate historical comparison. October was used for calibration threshold selection. The reference overlaps calibrator fitting, so it is descriptive. A new reference identity starts a separate series. Restart the worker on artifact changes.

The ignored backend/logs/advanced_shadow/drift directory holds reference.json and daily.sqlite3. The monitor keeps only daily bin counts, error sums and label totals, grouped by UTC processing date, population and reference identity. Data older than 90 days is pruned on writes. The seven-day report includes today. Every 500 successful daily events per population the worker checks the day so far and logs warnings. Use the command for rolling periods. Check advanced_shadow_report for missing references, drift errors or skipped shadow events. Dropped jobs do not enter the statistics.

PSI compares 23 model features plus the Isolation Forest score, raw prediction and calibrated prediction with reference bins. Each bin receives a half-count for stability. Review at 0.10 and high shift at 0.25 are heuristic thresholds. The alert rate check requires a change above both 0.2 percentage points and three estimated standard errors. The raw global threshold remains 0.16.

Require 500 rows for distribution checks. Metrics using labels require at least 500 labeled payments and 30 positive labels. Precision additionally needs 30 labeled alerts. Review a drop of five percentage points in precision or recall, an ECE increase of 0.001 or a Brier increase of 0.0005. ECE uses ten fixed probability bins. These rules are initial screening criteria. Validate thresholds for the intended population. Only simulated labels are counted. Other traffic is compared against a synthetic reference for input and score shifts only. Missing real outcomes or delayed verdicts are not treated as legitimate payments.

Historical replay flagged a 24-hour activity shift (PSI 0.2455, mean count 4.19 to 5.95), merchant share (PSI 0.1522, nearly unchanged mean) and alert rate (0.665% to 0.377%). Precision changed from 69.67% to 70.97% and recall from 96.71% to 95.65%. No performance or calibration rule fired. Investigate population and seasonal changes before considering retraining.
