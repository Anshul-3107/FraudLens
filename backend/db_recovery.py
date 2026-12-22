"""Create a PostgreSQL archive or rehearse recovery on disposable databases."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def run(binary, pg_bin, env, *args, **kwargs):
    tool = pg_bin / binary if pg_bin else binary
    return subprocess.run([str(tool), *args], check=True, env=env, **kwargs)


def backup(output, pg_bin, env):
    if output.suffix != ".pgdump" or output.exists():
        raise ValueError("Choose an unused .pgdump filename")
    if not env.get("PGDATABASE") or not env.get("PGHOST"):
        raise ValueError("Set PGDATABASE and PGHOST explicitly")
    partial = output.with_suffix(".pgdump.partial")
    fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            run("pg_dump", pg_bin, env, "--no-password", "--format=custom", stdout=stream)
        run("pg_restore", pg_bin, env, "--list", partial, stdout=subprocess.DEVNULL)
        os.link(partial, output)
    finally:
        partial.unlink(missing_ok=True)


def drill(tmp, args, port, password):
    env = dict(os.environ, PGHOST="127.0.0.1", PGPORT=str(port), PGUSER="postgres",
               PGDATABASE="postgres", PGPASSWORD=password, PGSSLMODE="disable",
               FRAUDLENS_ENV="development", DATABASE_URL=" ", DB_ENGINE="postgres",
               DB_HOST="127.0.0.1", DB_PORT=str(port), DB_NAME="postgres",
               DB_USER="postgres", DB_PASSWORD=password)
    for key in ("PGSERVICE", "PGHOSTADDR", "PGOPTIONS"):
        env.pop(key, None)
    manage = [sys.executable, "-B", Path(__file__).with_name("manage.py")]
    subprocess.run([*manage, "migrate", "--noinput", "--verbosity=0"], check=True, env=env)
    subprocess.run([*manage, "shell", "-c", """
from transactions.models import Card, Transaction, Alert
from django.utils.timezone import now
card = Card.objects.create(card_ref='drill')
txn = Transaction.objects.create(card=card, merchant='Test', amount='42.25', category='misc_pos',
                                 occurred_at=now(), trans_ref='recovery-check')
Alert.objects.create(transaction=txn, score=0.9, threshold=0.5)
"""], env=env, check=True)
    archive = tmp / "exercise.pgdump"
    backup(archive, args.pg_bin, env)
    run("createdb", args.pg_bin, env, "recovered")
    run("pg_restore", args.pg_bin, env, "--exit-on-error", "--single-transaction",
        "--no-owner", "--no-privileges", "--dbname=recovered", archive)
    env["DB_NAME"] = "recovered"
    subprocess.run([*manage, "migrate", "--check"], check=True, env=env)
    subprocess.run([*manage, "shell", "-c", """
from transactions.models import Alert
record = Alert.objects.select_related('transaction__card').get()
if (record.transaction.card.card_ref, record.transaction.trans_ref,
    str(record.transaction.amount), record.score) != ('drill', 'recovery-check', '42.25', 0.9):
    raise RuntimeError('Restored data mismatch')
"""], env=env, check=True)
    print("Recovery drill passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--backup", type=Path)
    mode.add_argument("--drill", action="store_true")
    args = parser.parse_args()
    if args.drill:
        if os.name != "nt" or not args.pg_bin:
            parser.error("The local Windows drill requires --pg-bin")
        from readiness_probe import isolated_postgres
        with TemporaryDirectory() as tmp:
            isolated_postgres(Path(tmp), args, exercise=drill)
    else:
        backup(args.backup, args.pg_bin, os.environ)
