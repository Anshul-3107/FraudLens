"""Isolated, local readiness probe. No external services, installs, or training."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import ctypes
import hashlib
from datetime import timedelta
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch


def peak_mib():
    if os.name == "nt":
        from ctypes import wintypes
        class Memory(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD),
                        ("peak", ctypes.c_size_t), ("rest", ctypes.c_size_t * 7)]
        info = Memory()
        info.size = ctypes.sizeof(info)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(info), info.size):
            raise ctypes.WinError()
        return round(info.peak / 2**20, 2)
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == "darwin" else 1024), 2)


def run(tmp, count_parallel, workers, pg=None):
    os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_staging", FRAUDLENS_ENV="staging",
                      DJANGO_ALLOWED_HOSTS="testserver", DJANGO_DEBUG="0", DATABASE_URL=" ", DB_ENGINE="sqlite",
                      DJANGO_SECRET_KEY=secrets.token_urlsafe(64), FRAUDLENS_STAGING_DB_PATH=str(tmp/"probe.sqlite3"),
                      ML_NORMALIZE_CURRENCY="1", ML_PERSONAL_DIR=str(tmp/"personal"),
                      SHADOW_MODE_ENABLED="0", ADVANCED_SHADOW_ENABLED="1", ADVANCED_DECISIONS_ENABLED="0",
                      FRAUDLENS_MODEL_MODE="ensemble", USE_DB_CACHE="0", DJANGO_THROTTLE_USER="10000/minute", DJANGO_THROTTLE_PAYMENT="10000/minute")
    import django
    from django.conf import settings
    if pg:
        settings.DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", **pg}}
    django.setup()
    import numpy as np
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connections
    from django.test import override_settings
    from django.utils import timezone
    from rest_framework.authtoken.models import Token
    from rest_framework.test import APIClient
    from transactions.models import Card, Transaction, Alert, UserBehaviorProfile
    from transactions import advanced_shadow as shadow, advanced_service as advanced
    from transactions.management.commands.advanced_shadow_report import summarize
    if pg:
        if connections["default"].settings_dict["NAME"] != pg["NAME"]:
            raise RuntimeError("Unexpected database")
    elif Path(connections["default"].settings_dict["NAME"]).resolve() != (tmp/"probe.sqlite3").resolve():
        raise RuntimeError("Probe requires a fresh disposable database")
    settings.ADVANCED_SHADOW_DIR = tmp/"logs"
    drift_reference = settings.BASE_DIR / "logs/advanced_shadow/drift/reference.json"
    if drift_reference.exists():
        target = settings.ADVANCED_SHADOW_DIR / "drift/reference.json"
        target.parent.mkdir(parents=True)
        target.write_bytes(drift_reference.read_bytes())
    settings.STATIC_ROOT = tmp/"static"
    settings.STATIC_ROOT.mkdir()
    call_command("migrate", interactive=False, verbosity=0)
    user = get_user_model().objects.create_user(username="probe")
    token = Token.objects.create(user=user)
    now = timezone.now().replace(microsecond=0)
    from transactions.artifact_release import RELEASE
    report = {"model_release": RELEASE, "database": "temporary PostgreSQL" if pg else "temporary SQLite",
              "parallel_count": count_parallel, "workers": workers, "before_models_peak_mib": peak_mib()}

    def client():
        c = APIClient(raise_request_exception=False)
        c.credentials(HTTP_AUTHORIZATION="Token " + token.key)
        return c

    from queue import SimpleQueue
    errors = SimpleQueue()

    def post(card, i, ref):
        c = client()
        payload = dict(card=card.pk, merchant="Test shop", amount="12.50" if i%4 else "920.00",
                       currency="USD", category="grocery_pos", trans_ref=ref,
                       occurred_at=(now + timedelta(seconds=i)).isoformat())
        start = perf_counter()
        resp = c.post("/api/transactions/", payload, format="json")
        elapsed = (perf_counter()-start)*1000
        if resp.status_code >= 500 and resp.exc_info:
            exc = resp.exc_info[1]
            errors.put(getattr(exc.__cause__, "sqlite_errorname", type(exc).__name__))
        if resp.status_code == 201:
            data = resp.json()
            assert data["transaction"]["currency"] == "USD"
            assert data["scoring"]["flagged"] == bool(data["alert_id"])
            assert data["transaction"]["has_alert"] == bool(data["alert_id"])
        return resp.status_code, elapsed

    def drain():
        shadow.drain(timeout=120)

    try:
        c = client()
        t0 = perf_counter()
        assert c.get("/api/health/").status_code == 200
        report["cold_health_ms"] = round((perf_counter()-t0)*1000, 2)
        report["baseline_peak_mib"] = peak_mib()
        card = Card.objects.create(owner=user, card_ref="probe")
        Transaction.objects.bulk_create([Transaction(card=card, amount=10, currency="USD",
            source="simulated", merchant="Test shop", category="grocery_pos",
            occurred_at=now-timedelta(hours=j+1), trans_ref=f"seed{j}") for j in range(2000)])
        for mode, parallel, count in [("baseline",1,24), ("shadow",1,24), ("parallel",workers,count_parallel)]:
            before = card.transactions.count()
            def request(i):
                try:
                    return post(card, i, f"{mode}-{i}")
                finally:
                    if parallel > 1:
                        connections.close_all()
            with override_settings(ADVANCED_SHADOW_ENABLED=mode!="baseline"):
                start = perf_counter()
                if parallel == 1:
                    results = [request(i) for i in range(count)]
                else:
                    with ThreadPoolExecutor(parallel) as pool:
                        results = list(pool.map(request, range(count)))
                duration = perf_counter()-start
                drain()
                drained = perf_counter()-start
            successful = [ms for code, ms in results if code == 201]
            report[mode] = dict(status=dict(Counter(code for code, _ in results)),
                                persisted=card.transactions.count()-before,
                                duration_s=round(duration, 3), drained_s=round(drained, 3),
                                success_per_sec=round(len(successful)/duration, 2),
                                latency_ms_p50_p95=np.percentile(successful, [50,95]).round(2).tolist() if successful else [],
                                peak_mib=peak_mib())
        report["profile"] = dict(expected=card.transactions.count()-2000,
                                 observed=UserBehaviorProfile.objects.get(card=card).total_txns)
        report["shadow_events"] = summarize(settings.ADVANCED_SHADOW_DIR)
        if drift_reference.exists() and settings.ADVANCED_DRIFT_ENABLED:
            import sqlite3
            from contextlib import closing
            path = settings.ADVANCED_SHADOW_DIR / "drift/daily.sqlite3"
            with closing(sqlite3.connect(path)) as db:
                report["drift_rows"] = sum(json.loads(row[0])["rows"]
                                           for row in db.execute("SELECT stats FROM daily"))
        with override_settings(ADVANCED_SHADOW_ENABLED=False):
            def retry(i):
                try:
                    return post(card, i, "same-reference")
                finally:
                    connections.close_all()
            with ThreadPoolExecutor(4) as pool:
                duplicate = list(pool.map(retry, range(4)))
            report["duplicate"] = dict(status=dict(Counter(code for code, _ in duplicate)),
                                       stored=Transaction.objects.filter(trans_ref="same-reference").count())
        # Corrupt copies only, never edit source artifacts.
        broken = tmp/"broken"
        folder = broken/"advanced_experiment"
        (folder/"calibration").mkdir(parents=True)
        src = Path(settings.ML_ARTIFACTS_DIR)
        report["artifact_sha256"] = {
            name: hashlib.sha256((src / name).read_bytes()).hexdigest()
            for name in ("threshold.json", "xgb_with_iso.joblib", "isolation_forest.joblib",
                         "advanced_experiment/combined.joblib",
                         "advanced_experiment/calibration/calibrators.json")
        }
        (folder/"calibration/calibrators.json").write_bytes((src/"advanced_experiment/calibration/calibrators.json").read_bytes())
        (broken/"isolation_forest.joblib").write_bytes((src/"isolation_forest.joblib").read_bytes())
        failures = {}
        for case in ("missing", "corrupt"):
            if case == "corrupt":
                (folder/"combined.joblib").write_bytes(b"invalid")
            try:
                advanced._bundle(broken)
            except (ValueError, FileNotFoundError) as exc:
                failures[case] = type(exc).__name__
        report["candidate_rejected"] = failures
        with patch.object(advanced, "_bundle", side_effect=ValueError("candidate unavailable")):
            report["candidate_failure_http"] = post(card, 99, "bad-candidate")[0]
            drain()
        with override_settings(ADVANCED_SHADOW_ENABLED=False):
            report["shadow_disabled_http"] = post(card, 100, "rollback")[0]
        with override_settings(ML_ARTIFACTS_DIR=broken):
            report["baseline_missing_health"] = c.get("/api/health/").status_code
        report["restored_health"] = c.get("/api/health/").status_code
        failures = Counter()
        while not errors.empty():
            failures[errors.get()] += 1
        report["server_errors"] = dict(failures)
        report["alerts"] = Alert.objects.count()
        report["peak_mib"] = peak_mib()
        return report
    finally:
        drain()
        shadow._pool.shutdown(wait=True)
        shadow._sink(settings.ADVANCED_SHADOW_DIR, os.getpid()).close()
        connections.close_all()
        import gc
        gc.collect()


def isolated_postgres(tmp, args, exercise=None):
    """Use a private loopback cluster with a random, single-run password."""
    import socket
    import subprocess

    binaries = args.pg_bin.resolve()
    data = tmp / "pgdata"
    password = secrets.token_urlsafe(32)
    pwfile = tmp / "bootstrap"
    pwfile.write_text(password + "\n", encoding="ascii")
    try:
        subprocess.run([binaries / "initdb.exe", "-D", data, "-U", "postgres",
                        "--auth=scram-sha-256", f"--pwfile={pwfile}", "--locale=C",
                        "-E", "UTF8"], check=True)
    finally:
        pwfile.unlink()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    ctl = [binaries / "pg_ctl.exe", "-D", data, "-w"]
    subprocess.run([*ctl, "start", "-l", tmp / "postgres.log",
                    "-o", f"-h 127.0.0.1 -p {port}"], check=True)
    try:
        return (exercise or run_postgres)(tmp, args, port, password)
    finally:
        subprocess.run([*ctl, "stop", "-m", "fast"], check=True)


def run_postgres(tmp, args, port=None, password=None):
    import getpass
    import psycopg
    from psycopg import sql

    name = "fraudlens_probe_" + secrets.token_hex(10)
    if password is None:
        port = int(os.environ.get("FRAUDLENS_PROBE_PORT", "5432"))
        password = getpass.getpass("Local postgres password: ")
    with psycopg.connect(host="127.0.0.1", port=port, user="postgres",
                         password=password, dbname="postgres", autocommit=True,
                         connect_timeout=5) as admin:
        identifier = sql.Identifier(name)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        try:
            return run(tmp, args.parallel_count, args.workers, {
                "NAME": name, "HOST": "127.0.0.1", "PORT": port,
                "USER": "postgres", "PASSWORD": password,
            })
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(identifier))


def failed_checks(report):
    n = report["parallel_count"]
    for mode, count in (("baseline", 24), ("shadow", 24), ("parallel", n)):
        if report[mode]["status"] != {201: count} or report[mode]["persisted"] != count:
            yield mode
    if report["profile"]["expected"] != report["profile"]["observed"]:
        yield "profile"
    expected = {
        "duplicate": {"status": {201: 1, 400: 3}, "stored": 1},
        "candidate_rejected": {"missing": "FileNotFoundError", "corrupt": "ValueError"},
        "candidate_failure_http": 201,
        "shadow_disabled_http": 201,
        "baseline_missing_health": 503,
        "restored_health": 200,
    }
    for key, value in expected.items():
        if report[key] != value:
            yield key
    if report["shadow_events"]["events"] != {"ok": report["shadow"]["persisted"] + report["parallel"]["persisted"]}:
        yield "shadow_events"
    if "drift_rows" in report and report["drift_rows"] != report["shadow_events"]["events"].get("ok", 0):
        yield "drift_rows"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--parallel-count", type=int, default=40)
    parser.add_argument("--workers", type=int, default=4)
    db = parser.add_mutually_exclusive_group()
    db.add_argument("--postgres", action="store_true", help="Use a disposable localhost database")
    db.add_argument("--pg-bin", type=Path, help="Start an isolated Windows PostgreSQL cluster using this bin directory")
    args = parser.parse_args()
    if not 1 <= args.parallel_count <= 2000 or not 1 <= args.workers <= 32:
        parser.error("Use 1-2000 requests and 1-32 workers")
    with TemporaryDirectory() as folder:
        if args.pg_bin:
            result = isolated_postgres(Path(folder), args)
        elif args.postgres:
            result = run_postgres(Path(folder), args)
        else:
            result = run(Path(folder), args.parallel_count, args.workers)
    result["failed_checks"] = list(failed_checks(result))
    text = json.dumps(result, indent=2)
    print(text)
    if args.output:
        args.output.write_text(text + "\n")
    if result["failed_checks"]:
        raise SystemExit("Readiness checks failed: " + ", ".join(result["failed_checks"]))
