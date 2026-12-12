"""Mesure le délai de décision du moteur sur un rejeu cadencé à une seconde."""

import json
import os
import time
from pathlib import Path

from fastapi.testclient import TestClient

from ics.dataset import windows
from ics.features import WINDOW


def benchmark():
    os.environ["ICS_DATABASE_URL"] = "sqlite:///runtime/latency.sqlite3"
    from ics.api import app

    results = []
    prefix = "/api/v1"
    with TestClient(app) as client:
        for _ in range(3):
            start = (int(time.time()) // WINDOW + 1) * WINDOW
            episode = next(windows(["S3"], start, seed=19))
            for tick in range(WINDOW):
                time.sleep(max(0, start + tick + 0.8 - time.time()))
                for branch, endpoint in (("physical", "telemetry"), ("network", "network-events")):
                    batch = [event for event in episode[branch] if int(event["ts"]) == start + tick]
                    if batch:
                        client.post(f"{prefix}/{endpoint}", json=batch).raise_for_status()
            deadline = time.monotonic() + 18
            while time.monotonic() < deadline:
                response = client.get(f"{prefix}/incidents?limit=20")
                response.raise_for_status()
                if any(row["ts"] == start for row in response.json()):
                    results.append(round(time.time() - start, 3))
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError("Aucun incident S3 détecté avant le délai maximum")
    return {"samples_seconds": results, "mean_seconds": round(sum(results) / len(results), 3),
            "max_seconds": max(results), "scope": "paced synthetic replay through FastAPI, SQLite, automatic worker"}


if __name__ == "__main__":
    report = json.dumps(benchmark(), indent=2)
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/latency.json").write_text(report, encoding="utf-8")
    print(report)
