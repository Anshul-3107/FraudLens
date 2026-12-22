"""Run outside the API process. Webhook delivery requires explicit opt-in."""
import argparse
import json
import os
import time
from urllib.parse import urlsplit

import requests


def probe(url):
    try:
        response = requests.get(url, timeout=(3, 8), allow_redirects=False)
        if response.status_code != 200:
            return "http_" + str(response.status_code)
        body = response.json()
        if not isinstance(body, dict) or body.get("service") != "fraudlens-backend":
            return "unexpected_response"
        if any(body.get(k) != "ok" for k in ("status", "database", "ml_models")):
            return "degraded"
        return "ok"
    except (requests.RequestException, ValueError) as exc:
        return type(exc).__name__


class Monitor:
    def __init__(self, webhook=None):
        self.webhook = webhook
        self.failures = 0
        self.alerted = False

    def observe(self, status):
        self.failures = 0 if status == "ok" else self.failures + 1
        if self.failures >= 3 and not self.alerted:
            event = "outage"
        elif self.alerted and not self.failures:
            event = "recovered"
        else:
            return
        payload = {"text": f"FraudLens API {event} ({status})"}
        print(json.dumps(payload), flush=True)
        if self.webhook:
            try:
                response = requests.post(self.webhook, json=payload, timeout=(3, 5),
                                         allow_redirects=False)
                if not 200 <= response.status_code < 300:
                    print("Webhook rejected alert", flush=True)
                    return
            except requests.RequestException:
                print("Webhook delivery failed", flush=True)
                return
        self.alerted = event == "outage"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args()
    target = urlsplit(args.url)
    if target.scheme != "https" and not (
        target.scheme == "http" and target.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        parser.error("Use HTTPS or a loopback HTTP endpoint")
    hook = os.getenv("FRAUDLENS_ALERT_WEBHOOK") if args.notify else None
    if args.notify and (not args.watch or not hook or urlsplit(hook).scheme != "https"):
        parser.error("Notification mode requires --watch and an HTTPS FRAUDLENS_ALERT_WEBHOOK")
    monitor = Monitor(hook)
    while True:
        status = probe(args.url)
        print(json.dumps({"status": status, "time": int(time.time())}), flush=True)
        if not args.watch:
            raise SystemExit(0 if status == "ok" else 1)
        monitor.observe(status)
        time.sleep(30)
