"""Invoked only inside verify_docker.py's disposable app and PostgreSQL network."""


def exercise(seconds):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timedelta, timezone
    from time import perf_counter
    from collections import Counter
    import json
    import numpy as np
    import requests
    from django.contrib.auth import get_user_model
    from rest_framework.authtoken.models import Token
    from transactions.models import Card, Transaction, Alert, UserBehaviorProfile

    user = get_user_model().objects.create_user(username="benchmark")
    token = Token.objects.create(user=user)
    card = Card.objects.create(owner=user, card_ref="probe")
    start = datetime(2025, 2, 4, 12, tzinfo=timezone.utc)
    Transaction.objects.bulk_create([
        Transaction(card=card, merchant="Shop", amount=10, currency="USD",
                    category="grocery_pos", occurred_at=start-timedelta(hours=i+1),
                    trans_ref=f"seed-{i}") for i in range(2000)])

    def client(worker):
        rows = []
        with requests.Session() as session:
            session.headers.update({"Authorization": "Token " + token.key, "X-Forwarded-Proto": "https"})
            while perf_counter() < deadline:
                i = len(rows)*8 + worker
                payload = dict(card=card.pk, merchant="Shop", category="grocery_pos",
                               currency="USD", amount="920.00" if (len(rows)+worker) % 4 == 0 else "12.50",
                               trans_ref=f"load-{i}", occurred_at=(start+timedelta(seconds=i)).isoformat())
                t = perf_counter()
                response = session.post("http://127.0.0.1:8000/api/transactions/", json=payload,
                                        timeout=30, allow_redirects=False)
                elapsed = (perf_counter()-t)*1000
                flagged = False
                if response.status_code == 201:
                    body = response.json()
                    flagged = body["scoring"]["flagged"]
                    if flagged != bool(body["alert_id"]) or flagged != body["transaction"]["has_alert"]:
                        raise RuntimeError("Alert mismatch")
                rows.append((response.status_code, elapsed, flagged))
                if len(rows) >= 10 and all(r[0] != 201 for r in rows[-10:]):
                    break
        return rows

    begin = perf_counter()
    deadline = begin + seconds
    with ThreadPoolExecutor(8) as pool:
        results = sum(pool.map(client, range(8)), [])
    duration = perf_counter()-begin
    statuses = Counter(row[0] for row in results)
    persisted = card.transactions.count()-2000
    profile = UserBehaviorProfile.objects.filter(card=card).values_list("total_txns", flat=True).first()
    alerts = Alert.objects.count()
    print(json.dumps(dict(seconds=round(duration, 2), clients=8, requests=len(results),
        statuses=statuses, persisted=persisted, profile=profile, alerts=alerts,
        success_per_second=round(statuses[201]/duration, 2),
        latency_ms_p50_p95_p99=np.percentile([r[1] for r in results], [50,95,99]).round(2).tolist(),
        consistent=(duration >= seconds and len(results) == statuses[201] == persisted == profile
                    and alerts == sum(r[2] for r in results)))))
