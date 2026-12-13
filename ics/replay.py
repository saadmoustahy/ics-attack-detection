"""Rejoue S0 à S3 via l'API, depuis des événements simulés sans trafic Modbus anormal."""

import argparse
import json
from pathlib import Path

import requests

from ics.dataset import windows
from ics.features import WINDOW


def run(api, export):
    # Well outside live processing, with separated scenarios for 20-second correlation.
    end = 1_789_000_000
    plan = ["S0", "S0", "S0", "S1", "S0", "S0", "S0", "S2", "S0", "S0", "S0", "S3"]
    start = end - len(plan) * WINDOW
    rows = list(windows(plan, start, seed=19))
    with requests.Session() as http:
        for branch, route in (("physical", "telemetry"), ("network", "network-events")):
            response = http.post(f"{api}/api/v1/{route}", json=[event for row in rows for event in row[branch]], timeout=30)
            response.raise_for_status()
        response = http.post(f"{api}/api/v1/process", json={"start": start, "end": end}, timeout=30)
        response.raise_for_status()
        interval = {"start": start, "end": end}
        detections = http.get(f"{api}/api/v1/detections", params=interval, timeout=15)
        detections.raise_for_status()
        incidents = http.get(f"{api}/api/v1/incidents", params=interval, timeout=15)
        incidents.raise_for_status()
    verification = []
    for index in (0, 3, 7, 11):
        row = rows[index]
        alerts = {result["branch"]: result["anomaly"] for result in detections.json() if result["ts"] == row["ts"]}
        hybrid = any(item["ts"] == row["ts"] for item in incidents.json())
        verification.append({"scenario": row["scenario"], "start_utc_epoch": row["ts"],
                             "end_utc_epoch": row["ts"] + WINDOW, "alerts": alerts, "hybrid": hybrid})
    export.mkdir(parents=True, exist_ok=True)
    (export / "replay.json").write_text(json.dumps(verification, indent=2), encoding="utf-8")
    (export / "dataset.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return verification


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8080")
    parser.add_argument("--export", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    print(json.dumps(run(args.api, args.export), indent=2))
