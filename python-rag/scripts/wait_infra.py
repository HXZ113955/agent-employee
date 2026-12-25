"""Bounded readiness wait for the isolated integration stack."""

import time

import httpx
from redis import Redis

deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    try:
        Redis(host="127.0.0.1", port=16379, socket_timeout=1).ping()
        with httpx.Client(timeout=2) as client:
            client.get("http://127.0.0.1:16333/readyz").raise_for_status()
            client.get("http://127.0.0.1:19000/minio/health/live").raise_for_status()
        print("Isolated infrastructure ready")
        break
    except Exception:  # noqa: BLE001 - readiness failures are expected and bounded
        time.sleep(1)
else:
    raise SystemExit("Infrastructure did not become ready within 60 seconds")
