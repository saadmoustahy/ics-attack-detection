"""Collecte, scoring et investigation des observations du laboratoire."""

import hashlib
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, IPvAnyAddress
from sqlalchemy import JSON, Column, Float, Index, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Session

from ics.features import ASSET, FEATURES, HYBRID_THRESHOLD, WINDOW, hybrid_score
from ics.investigation import investigation_pdf
from ics.models import MODEL_DIR, VERSION, assess, load_models

PREFIX = "/api/v1"
LOG = logging.getLogger(__name__)
DATABASE = os.getenv("ICS_DATABASE_URL", "sqlite:///runtime/lab.sqlite3")
CORRELATION_SECONDS = 20
ASSETS = [{"asset_id": ASSET, "name": "Station d'eau virtuelle", "type": "PLC", "ip": "10.10.10.10", "zone": "ICS-LAN"}]
PROCESS_LOCK = threading.Lock()


class Base(DeclarativeBase):
    pass


class Observation(Base):
    __tablename__ = "observations"
    id = Column(String(64), primary_key=True)
    ts = Column(Float, nullable=False)
    asset = Column(String(64), nullable=False)
    branch = Column(String(16), nullable=False)
    payload = Column(JSON, nullable=False)
    __table_args__ = (Index("idx_observation_window", "ts", "asset", "branch"),)


class Detection(Base):
    __tablename__ = "detection_results"
    id = Column(String(96), primary_key=True)
    ts = Column(Float, index=True, nullable=False)
    asset = Column(String(64), nullable=False)
    branch = Column(String(16), nullable=False)
    payload = Column(JSON, nullable=False)


class Incident(Base):
    __tablename__ = "incidents"
    id = Column(String(96), primary_key=True)
    ts = Column(Float, index=True, nullable=False)
    payload = Column(JSON, nullable=False)


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    ts: float = Field(gt=0, lt=4_102_444_800)
    asset: Literal["plc-water-01"] = ASSET
    source: str = Field(min_length=1, max_length=64)


class Telemetry(Event):
    level: float | None = Field(ge=0, le=100)
    pressure: float | None = Field(ge=0)
    flow: float | None = Field(ge=0)
    pump: bool
    valve: bool
    alarm: bool = False


class NetworkEvent(Event):
    src: IPvAnyAddress
    dst: IPvAnyAddress
    function: str = Field(min_length=1, max_length=100)
    kind: Literal["request", "response", "connection"]
    exception: str | None = Field(default=None, max_length=128)
    uid: str | None = Field(default=None, max_length=64)
    raw: dict | None = None


class ProcessRange(BaseModel):
    start: int = Field(gt=0)
    end: int = Field(gt=0)


engine = create_engine(DATABASE)


def background(stop, models):
    while not stop.wait(5):
        latest = (int(time.time()) - 3) // WINDOW * WINDOW
        try:
            process(latest - 60, latest, models)
        except Exception:
            LOG.exception("Échec du traitement des fenêtres récentes")


@asynccontextmanager
async def lifespan(app):
    if DATABASE.startswith("sqlite:///runtime/"):
        Path("runtime").mkdir(exist_ok=True)
    Base.metadata.create_all(engine)
    app.state.models = load_models()
    stop = threading.Event()
    worker = threading.Thread(target=background, args=(stop, app.state.models), daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5)


app = FastAPI(title="ICS Detection Lab", version="1.0", lifespan=lifespan)


def observations(items, branch):
    payloads = [item.model_dump(mode="json") for item in items]
    with PROCESS_LOCK, Session(engine) as session, session.begin():
        inserted = 0
        for event in payloads:
            event_id = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()
            if session.get(Observation, event_id) is None:
                session.add(Observation(id=event_id, ts=event["ts"], asset=event["asset"], branch=branch,
                                        payload=event | {"ingested_at": time.time()}))
                inserted += 1
    return {"received": len(items), "inserted": inserted}


def process(start, end, models):
    first = start // WINDOW * WINDOW
    with PROCESS_LOCK, Session(engine) as session, session.begin():
        records = session.scalars(select(Observation).where(Observation.ts >= first, Observation.ts < end)
                                  .order_by(Observation.ts, Observation.id)).all()
        groups = {}
        for record in records:
            if record.payload.get("kind") == "connection":
                continue
            key = (int(record.ts) // WINDOW * WINDOW, record.asset, record.branch)
            groups.setdefault(key, []).append(record)
        updated = 0
        for (timestamp, asset, branch), group in groups.items():
            values = FEATURES[branch]([observation.payload for observation in group])
            detection_id = f"{timestamp}:{asset}:{branch}"
            previous = session.get(Detection, detection_id)
            evidence = [observation.id for observation in group]
            if previous and previous.payload["evidence"] == evidence and previous.payload["version"] == VERSION:
                continue
            result = assess(models, branch, values)
            latency = max(0, time.time() - timestamp) if abs(time.time() - timestamp) < 300 else None
            payload = result | {"id": detection_id, "ts": timestamp, "asset": asset, "branch": branch,
                                "features": values, "evidence": evidence,
                                "anomaly_latency_seconds": latency if result["anomaly"] else None}
            session.merge(Detection(id=detection_id, ts=timestamp, asset=asset, branch=branch, payload=payload))
            updated += 1
        session.flush()
        nearby = session.scalars(select(Detection).where(Detection.ts >= first - 2 * CORRELATION_SECONDS,
                                                        Detection.ts < end + CORRELATION_SECONDS)).all()
        existing = session.scalars(select(Incident).where(Incident.ts >= first - CORRELATION_SECONDS,
                                                          Incident.ts < end)).all()
        desired = {}
        active = [row for row in nearby if row.payload["anomaly"]]
        network = [row for row in active if row.branch == "network"]
        physical = [row for row in active if row.branch == "physical"]
        for net in network:
            candidates = [row for row in physical if row.asset == net.asset and abs(row.ts - net.ts) <= CORRELATION_SECONDS]
            if not first - CORRELATION_SECONDS <= net.ts < end or not candidates:
                continue
            def proximity_for(row):
                return 1 - abs(row.ts - net.ts) / (CORRELATION_SECONDS + WINDOW)

            phy = max(candidates, key=lambda row: (hybrid_score(net.payload["score"], row.payload["score"],
                                                                proximity_for(row)), -row.ts))
            proximity = proximity_for(phy)
            score = hybrid_score(net.payload["score"], phy.payload["score"], proximity)
            if score < HYBRID_THRESHOLD:
                continue
            key = f"{int(net.ts)}:{net.asset}:hybrid"
            payload = {"id": key, "asset": net.asset, "ts": net.ts, "first_seen": min(net.ts, phy.ts),
                       "last_seen": max(net.ts, phy.ts), "score": round(score, 4),
                       "severity": "élevée" if score >= 0.8 else "modérée", "status": "suspect",
                       "detection_ids": [net.id, phy.id], "proximity": round(proximity, 4),
                       "hypothesis": "Qualification par un analyste",
                       "explanation": "Deux alertes sur le même actif dans la fenêtre de corrélation."}
            desired[key] = payload
            session.merge(Incident(id=key, ts=net.ts, payload=payload))
        for row in existing:
            if row.id not in desired:
                session.delete(row)
    return {"updated_detections": updated, "correlated": len(desired)}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post(PREFIX + "/telemetry")
def ingest_telemetry(items: Telemetry | list[Telemetry]):
    return observations(items if isinstance(items, list) else [items], "physical")


@app.post(PREFIX + "/network-events")
def ingest_network(items: NetworkEvent | list[NetworkEvent]):
    return observations(items if isinstance(items, list) else [items], "network")


@app.post(PREFIX + "/process")
def process_range(interval: ProcessRange):
    if not 0 < interval.end - interval.start <= 7200 or interval.end % WINDOW:
        raise HTTPException(422, "Intervalle positif de deux heures maximum, fin alignée sur 10 secondes.")
    return process(interval.start, interval.end, app.state.models)


@app.get(PREFIX + "/assets")
def assets():
    return ASSETS


@app.get(PREFIX + "/evaluation")
def evaluation():
    report = json.loads((MODEL_DIR / "evaluation.json").read_text(encoding="utf-8"))
    for key in ("metrics", "ablation_any_anomaly"):
        for row in report[key].values():
            correct = row["tp"] + row["tn"]
            row.setdefault("accuracy", correct / max(1, correct + row["fp"] + row["fn"]))
    experiments = Path(os.getenv("ICS_EXPERIMENT_DIR", str(MODEL_DIR)))
    for key, filename in (("advanced", "advanced-evaluation.json"), ("latency", "latency.json")):
        path = experiments / filename
        if path.is_file():
            report[key] = json.loads(path.read_text(encoding="utf-8"))
    return report


@app.get(PREFIX + "/observations")
def list_observations(branch: Literal["network", "physical"], source: str | None = None,
                      limit: int = Query(200, ge=1, le=2000)):
    with Session(engine) as session:
        query = select(Observation).where(Observation.branch == branch)
        if source:
            query = query.where(Observation.payload["source"].as_string() == source)
        return [row.payload | {"id": row.id} for row in session.scalars(query.order_by(Observation.ts.desc()).limit(limit))]


@app.get(PREFIX + "/detections")
def list_detections(limit: int = Query(200, ge=1, le=2000), start: int | None = None, end: int | None = None):
    return list_history(Detection, limit, start, end)


@app.get(PREFIX + "/incidents")
def list_incidents(limit: int = Query(200, ge=1, le=2000), start: int | None = None, end: int | None = None):
    return list_history(Incident, limit, start, end)


def list_history(model, limit, start, end):
    query = select(model)
    if start is not None:
        query = query.where(model.ts >= start)
    if end is not None:
        query = query.where(model.ts < end)
    with Session(engine) as session:
        return [row.payload for row in session.scalars(query.order_by(model.ts.desc()).limit(limit))]


@app.get(PREFIX + "/incidents/{incident_id}")
def incident_detail(incident_id: str):
    with Session(engine) as session:
        incident = session.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(404, "Incident introuvable")
        detections = [session.get(Detection, detection_id).payload for detection_id in incident.payload["detection_ids"]]
        ids = [event_id for row in detections for event_id in row["evidence"]]
        events = session.scalars(select(Observation).where(Observation.id.in_(ids)).order_by(Observation.ts))
        return incident.payload | {"detections": detections,
                                   "timeline": [row.payload | {"id": row.id, "branch": row.branch} for row in events]}


@app.get(PREFIX + "/incidents/{incident_id}/report.pdf", response_class=Response,
         responses={200: {"content": {"application/pdf": {}}, "description": "Rapport d’investigation PDF"}})
def incident_report(incident_id: str, disposition: Literal["attachment", "inline"] = "attachment"):
    detail = incident_detail(incident_id)
    filename = f'investigation-{detail["id"].replace(":", "-")}.pdf'
    return Response(investigation_pdf(detail), media_type="application/pdf",
                    headers={"Content-Disposition": f'{disposition}; filename="{filename}"',
                             "Cache-Control": "no-store"})
