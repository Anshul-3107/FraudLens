"""Exercise prebuilt Linux images on an isolated Docker network. No pulls or builds."""
import json
import argparse
from pathlib import Path
import os
import secrets
import subprocess
from time import monotonic, sleep


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--load-report", type=Path)
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--local-scorer", action="store_true")
    parser.add_argument("--local-backend", action="store_true")
    parser.add_argument("--test-contracts", action="store_true",
                        help="Run API and PostgreSQL tests on the disposable service")
    args = parser.parse_args()
    if not 10 <= args.seconds <= 1800:
        parser.error("Duration must be 10-1800 seconds")
    net = "fraudlens-check-" + secrets.token_hex(8)
    db, app = net + "-db", net + "-app"
    env = dict(os.environ, DJANGO_SECRET_KEY=secrets.token_urlsafe(64),
               POSTGRES_PASSWORD=secrets.token_urlsafe(32))
    env["DB_PASSWORD"] = env["POSTGRES_PASSWORD"]

    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, env=env, timeout=120).strip()

    def wait(container, *args):
        deadline = monotonic() + 120
        while monotonic() < deadline:
            if docker("inspect", "-f", "{{.State.Running}}", container) != "true":
                break
            check = subprocess.run(["docker", "exec", container, *args],
                                   capture_output=True, timeout=20)
            if check.returncode == 0:
                return check.stdout.decode()
            sleep(2)
        raise RuntimeError(f"Readiness timed out for {container}")

    for image in ("postgres:17", "fraudlens:verify"):
        docker("image", "inspect", image, "--format", "{{.Id}}")
    docker("network", "create", "--internal", net)
    created = []
    try:
        run = ["run", "--pull=never", "-d", "--network", net]
        created.append(docker(*run, "--name", db, "--tmpfs", "/var/lib/postgresql/data",
                              "-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_DB=fraudlens", "postgres:17"))
        wait(db, "pg_isready", "-h", "127.0.0.1", "-U", "postgres", "-d", "fraudlens")
        extra = []
        if args.load_report:
            extra += ["-e", "DJANGO_THROTTLE_USER=20000/minute", "-e", "DJANGO_THROTTLE_PAYMENT=20000/minute",
                      "-e", "GUNICORN_CMD_ARGS=--access-logfile=- --access-logformat=probe:%(p)s:%(s)s:%(m)s"]
        if args.local_backend:
            for name in ("config", "transactions", "manage.py"):
                source = Path(__file__).resolve().parent / "backend" / name
                extra += ["--mount", f"type=bind,src={source},dst=/app/backend/{name},readonly"]
        elif args.local_scorer:
            source = Path(__file__).resolve().parent / "backend/transactions/ml_service.py"
            extra += ["--mount", f"type=bind,src={source},dst=/app/backend/transactions/ml_service.py,readonly"]
        created.append(docker(*run, *extra, "--name", app, "-e", "FRAUDLENS_ENV=production",
                              "-e", "DJANGO_SECRET_KEY", "-e", "DJANGO_DEBUG=0",
                              "-e", "DJANGO_ALLOWED_HOSTS=127.0.0.1", "-e", "DB_ENGINE=postgres",
                              "-e", "DB_HOST=" + db, "-e", "DB_PASSWORD", "fraudlens:verify"))
        health = ["python", "-c", """
import urllib.request
req = urllib.request.Request('http://127.0.0.1:8000/api/health/',
                             headers={'X-Forwarded-Proto': 'https'})
print(urllib.request.urlopen(req, timeout=10).read().decode())
"""]
        for attempt in range(2):
            if attempt:
                docker("restart", app)
            status = json.loads(wait(app, *health))
            if any(status[key] != "ok" for key in ("status", "database", "ml_models")):
                raise RuntimeError(status)
            print(status)
        manage = ["exec", app, "python", "backend/manage.py"]
        if args.local_backend:
            docker(*manage, "shell", "-c", """
from django.test import Client
client = Client(HTTP_HOST='127.0.0.1')
assert client.get('/api/v1/health/', secure=True).status_code == 200
assert client.get('/api/v1/cards/', secure=True).status_code == 401
assert client.get('/api/v1/cards/').status_code == 301
""")
        docker(*manage, "check", "--deploy", "--fail-level", "WARNING")
        docker(*manage, "migrate", "--check")
        if args.test_contracts:
            docker(*manage, "check_payment_integrity")
            print(docker("exec", "-e", "FRAUDLENS_ENV=development", "-e", "DJANGO_DEBUG=0",
                         "-e", "BENCHMARK_PLANS=1", app, "python", "backend/manage.py",
                         "test", "--noinput", "transactions.test_scale", "transactions.test_storage_contract",
                         "transactions.test_openapi", "transactions.test_cleanup",
                         "transactions.test_notification_retries", "transactions.test_rate_limits"))
        docker(*manage, "shell", "-c", """
from django.core.cache import cache
from django.conf import settings
from pathlib import Path
cache.set('probe', 'ready', 30)
if cache.get('probe') != 'ready' or not (Path(settings.STATIC_ROOT)/'admin/css/base.css').is_file():
    raise RuntimeError('Database cache or static collection failed')
""")
        docker(*manage, "shell", "-c", """
from datetime import datetime, timedelta, timezone
from django.db import transaction
from transactions.models import Card, Transaction
from transactions.ml_service import compute_features, features_from_history
import math
with transaction.atomic():
    card = Card.objects.create(card_ref='parity-check')
    now = datetime(2025, 2, 4, 12, 0, 0, 500000, tzinfo=timezone.utc)
    for i, age in enumerate([0, -1, 1, 3600.4, 3600.6, 86400.4, 86400.6, 90000]):
        Transaction.objects.create(card=card, occurred_at=now-timedelta(seconds=age),
            merchant='Shop' if i%2 else 'Other', category='grocery_pos', amount=10+i/10,
            trans_ref=f'parity-{i}')
    for when in [now-timedelta(days=2), now-timedelta(hours=24), now]:
        args = dict(card=card, occurred_at=when, merchant='Shop', category='grocery_pos', amount=12)
        history = list(card.transactions.filter(occurred_at__lt=when).order_by('occurred_at', 'id')
                       .values_list('amount', 'occurred_at', 'merchant', 'category'))
        expected = features_from_history(history, **args)
        actual = compute_features(**args)
        for name, value in expected.items():
            if not math.isclose(value, actual[name], abs_tol=1e-10, rel_tol=1e-10):
                raise RuntimeError('PostgreSQL feature mismatch: ' + name)
    transaction.set_rollback(True)
""")
        if args.load_report:
            import collections
            docker("cp", "docker_load.py", app + ":/tmp/docker_load.py")
            output = subprocess.check_output(["docker", "exec", app, "python", "backend/manage.py",
                "shell", "-c", "exec(open('/tmp/docker_load.py').read()); exercise(%d)" % args.seconds],
                text=True, timeout=args.seconds + 180)
            report = json.loads(output.splitlines()[-1])
            logs = subprocess.check_output(["docker", "logs", app], stderr=subprocess.STDOUT, text=True)
            if not report["consistent"]:
                print([line for line in logs.splitlines() if "Error:" in line][:10])
            counts = collections.Counter(line.split(":")[1] for line in logs.splitlines()
                                         if line.startswith("probe:") and line.endswith(":201:POST"))
            report.update(workers=dict(counts), local_scorer=args.local_scorer or args.local_backend,
                          local_backend=args.local_backend)
            result = json.dumps(report, indent=2)
            args.load_report.write_text(result + "\n")
            print(result)
            if len(counts) != 2 or sum(counts.values()) != report["requests"] or not report["consistent"]:
                raise RuntimeError("Check worker coverage and persistence in the load report")
        print("Deployment checks passed")
    finally:
        for container in reversed(created):
            subprocess.run(["docker", "rm", "-fv", container], check=False)
        docker("network", "rm", net)


if __name__ == "__main__":
    main()
