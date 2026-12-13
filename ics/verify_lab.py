"""Vérifie le parcours HMI → Zeek/API → SOC d'un laboratoire démarré."""

import argparse
import json
import time
from pathlib import Path

import requests

from ics.replay import run


def get(url):
    response = requests.get(url, timeout=5)
    response.raise_for_status()
    return response.json()


def verify(api, hmi, soc, export):
    deadline = time.monotonic() + 60
    api_base = f"{api}/api/v1"
    while True:
        try:
            measurement = get(f"{hmi}/hmi/measurement")
            telemetry = get(f"{api_base}/observations?branch=physical&source=hmi&limit=20")
            network = get(f"{api_base}/observations?branch=network&source=zeek&limit=100")
            now = time.time()
            recent_requests = [row for row in network if row["kind"] == "request" and row["ts"] > now - 30]
            functions = {row["function"] for row in recent_requests}
            if (measurement.get("online") and any(row["ts"] > now - 30 for row in telemetry)
                    and {"read_input_registers", "read_coils"}.issubset(functions)):
                break
        except requests.RequestException:
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("Le flux HMI/Zeek/API n’a pas été observé en 60 secondes.")
        time.sleep(2)
    scenarios = run(api, export)
    expected = [(False, False, False), (True, False, False), (False, True, False), (True, True, True)]
    for row, (net, phy, hybrid) in zip(scenarios, expected, strict=True):
        assert row["alerts"] == {"network": net, "physical": phy} and row["hybrid"] == hybrid, row
    timestamp = scenarios[-1]["start_utc_epoch"]
    incident = next(iter(get(f"{api_base}/incidents?start={timestamp}&end={timestamp + 1}")))
    detail = get(f"{api_base}/incidents/{incident['id']}")
    assert {row["branch"] for row in detail["timeline"]} == {"physical", "network"}
    assert all(row["explanations"] for row in detail["detections"])
    report_url = f"{api_base}/incidents/{incident['id']}/report.pdf"
    pdf = requests.get(report_url, timeout=10)
    pdf.raise_for_status()
    assert pdf.headers["Content-Type"] == "application/pdf" and pdf.content.startswith(b"%PDF-")
    assert pdf.headers["Content-Disposition"].startswith("attachment;")
    preview = requests.get(report_url, params={"disposition": "inline"}, timeout=10)
    preview.raise_for_status()
    assert preview.headers["Content-Disposition"].startswith("inline;")
    assert preview.headers["Content-Type"] == "application/pdf" and preview.content.startswith(b"%PDF-")
    (export / "investigation-s3.pdf").write_bytes(pdf.content)
    assert get(f"{api}/health")["status"] == "ok"
    response = requests.get(f"{soc}/_stcore/health", timeout=5)
    response.raise_for_status()
    result = {"hmi_sample": measurement, "zeek_functions": sorted(functions),
              "zeek_example": recent_requests[0]["raw"], "scenarios": scenarios,
              "incident": detail["id"], "evidence_count": len(detail["timeline"]), "soc_health": response.text,
              "investigation_pdf_bytes": len(pdf.content)}
    (export / "verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8080")
    parser.add_argument("--hmi", default="http://127.0.0.1:1880")
    parser.add_argument("--soc", default="http://127.0.0.1:8501")
    parser.add_argument("--export", default=Path("artifacts"), type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.api, args.hmi, args.soc, args.export), indent=2))
