"""Collecteur incrémental des journaux JSON Zeek pour l'actif virtuel."""

import argparse
import json
import logging
import os
import re
import time
from pathlib import Path

import requests

from ics.features import ASSET

LOG = logging.getLogger(__name__)
LOGS = ("modbus.log", "conn.log")


def normalise(record, log, plc_ip, plc_port):
    if record.get("id.resp_h") != plc_ip or record.get("id.resp_p") != plc_port:
        return None
    kind = {"REQ": "request", "RESP": "response"}.get(record.get("pdu_type"))
    if log == "conn.log":
        kind = "connection"
    if kind is None:
        return None
    function = re.sub(r"[^a-z0-9]+", "_", record.get("func", "connection").lower()).strip("_")
    return {"ts": record["ts"], "asset": ASSET, "source": "zeek", "src": record["id.orig_h"],
            "dst": record["id.resp_h"], "kind": kind, "function": function or "unknown",
            "exception": record.get("exception") or None, "uid": record.get("uid"), "raw": record}


def follow(directory, checkpoints, api, plc_ip, plc_port):
    offsets = json.loads(checkpoints.read_text()) if checkpoints.exists() else {}
    with requests.Session() as http:
        while True:
            for name in LOGS:
                path = directory / name
                try:
                    with path.open("rb") as stream:
                        stat = os.fstat(stream.fileno())
                        inode = f"{stat.st_dev}:{stat.st_ino}"
                        previous = offsets.get(name, {})
                        if previous.get("inode") == inode and previous["offset"] <= stat.st_size:
                            stream.seek(previous["offset"])
                        batch = []
                        position = stream.tell()
                        for _ in range(500):
                            line = stream.readline()
                            if not line.endswith(b"\n"):
                                break
                            position = stream.tell()
                            try:
                                row = normalise(json.loads(line), name, plc_ip, plc_port)
                                if row:
                                    batch.append(row)
                            except (ValueError, KeyError) as error:
                                LOG.warning("Entrée Zeek ignorée dans %s à %s (%s)", name, position, error)
                    if batch:
                        response = http.post(f"{api}/api/v1/network-events", json=batch, timeout=10)
                        response.raise_for_status()
                    cursor = {"inode": inode, "offset": position}
                    if offsets.get(name) != cursor:
                        offsets[name] = cursor
                        temporary = checkpoints.with_suffix(".tmp")
                        temporary.write_text(json.dumps(offsets))
                        temporary.replace(checkpoints)
                except FileNotFoundError:
                    continue
                except requests.RequestException as error:
                    LOG.warning("Remise Zeek différée (%s)", error)
            time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", default="runtime/zeek", type=Path)
    parser.add_argument("--checkpoints", type=Path, default=Path("runtime/zeek-offsets.json"))
    parser.add_argument("--api", default="http://127.0.0.1:8080")
    parser.add_argument("--plc-ip", default="10.10.10.10")
    parser.add_argument("--plc-port", default=502, type=int)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    args.checkpoints.parent.mkdir(parents=True, exist_ok=True)
    follow(args.directory, args.checkpoints, args.api, args.plc_ip, args.plc_port)


if __name__ == "__main__":
    main()
