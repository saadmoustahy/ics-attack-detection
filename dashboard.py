import os

import pandas as pd
import requests
import streamlit as st

API = os.getenv("ICS_API", "http://127.0.0.1:8080") + "/api/v1"
st.set_page_config(page_title="ICS · Supervision SOC", page_icon="◉", layout="wide")


def fetch(path):
    try:
        response = requests.get(API + path, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        st.error(f"API indisponible ({error})")
        st.stop()


def table(rows, columns):
    if not rows:
        st.info("Aucune observation disponible pour cette vue.")
        return
    frame = pd.DataFrame(rows)
    if "ts" in frame:
        frame["ts"] = pd.to_datetime(frame["ts"], unit="s", utc=True)
    st.dataframe(frame.reindex(columns=columns), use_container_width=True, hide_index=True)


st.sidebar.title("ICS · SOC")
st.sidebar.caption("Station virtuelle de traitement d’eau")
page = st.sidebar.radio("Navigation", ["Vue d’ensemble", "Procédé", "Réseau", "Détection IA", "Incidents", "Rapports"])
if st.sidebar.button("Actualiser", use_container_width=True):
    st.rerun()
st.title(page)

if page == "Vue d’ensemble":
    assets = fetch("/assets")
    incidents = fetch("/incidents")
    detections = fetch("/detections")
    alerts = [row for row in detections if row["anomaly"]]
    for column, (label, value) in zip(st.columns(3), (
        ("Actifs suivis", len(assets)), ("Alertes récentes", len(alerts)), ("Incidents corrélés", len(incidents)),
    )):
        column.metric(label, value)
    st.subheader("Alertes récentes")
    table(alerts, ["ts", "asset", "branch", "score", "threshold", "version"])
    st.subheader("Actifs")
    table(assets, ["asset_id", "name", "ip", "zone"])

elif page == "Procédé":
    source = st.selectbox("Source", ["hmi", "simulation"])
    data = fetch(f"/observations?branch=physical&source={source}&limit=400")
    if data:
        latest = data[0]
        for column, key, label, unit in zip(st.columns(3), ("level", "pressure", "flow"),
                                           ("Niveau", "Pression", "Débit"), ("%", "bar", "L/s")):
            column.metric(label, f"{latest[key]:.2f} {unit}" if latest[key] is not None else "Indisponible")
        st.caption(f"Pompe {'en marche' if latest['pump'] else 'arrêtée'} · Vanne {'ouverte' if latest['valve'] else 'fermée'}")
        history = pd.DataFrame(data).sort_values("ts")
        history["ts"] = pd.to_datetime(history["ts"], unit="s", utc=True)
        for column, variable, label in zip(st.columns(3), ("level", "pressure", "flow"),
                                          ("Niveau (%)", "Pression (bar)", "Débit (L/s)")):
            column.line_chart(history.rename(columns={variable: label}), x="ts", y=label)
    table(data, ["ts", "asset", "level", "pressure", "flow", "pump", "valve", "alarm"])

elif page == "Réseau":
    source = st.selectbox("Source", ["zeek", "fixture"])
    rows = fetch(f"/observations?branch=network&source={source}")
    table(rows, ["ts", "src", "dst", "kind", "function", "exception", "uid"])

elif page == "Détection IA":
    report = fetch("/evaluation")
    st.caption(f"{report['version']} · Fenêtres de {report['window_seconds']} secondes · Évaluation synthétique")
    st.dataframe(pd.DataFrame(report["metrics"]).T, use_container_width=True)
    if advanced := report.get("advanced"):
        st.subheader("Comparaison hors ligne")
        metrics = {name: model["metrics"] for name, model in advanced.items() if isinstance(model, dict)}
        st.dataframe(pd.DataFrame(metrics).T, use_container_width=True)
    st.subheader("Scores par fenêtre")
    table(fetch("/detections"), ["ts", "asset", "branch", "score", "threshold", "anomaly", "anomaly_latency_seconds"])

elif page == "Incidents":
    incidents = fetch("/incidents")
    table(incidents, ["ts", "id", "asset", "severity", "score", "status"])
    if incidents:
        selected = st.selectbox("Ouvrir une investigation", [row["id"] for row in incidents])
        detail = fetch(f"/incidents/{selected}")
        try:
            report = requests.get(f"{API}/incidents/{selected}/report.pdf", timeout=10)
            report.raise_for_status()
        except requests.RequestException:
            st.warning("L’export PDF de cette investigation est indisponible.")
        else:
            st.download_button("Télécharger le rapport d’investigation (PDF)", report.content,
                               f"investigation-{selected.replace(':', '-')}.pdf", "application/pdf")
        st.info(detail["explanation"])
        st.caption(f"Qualification MITRE ATT&CK ICS · {detail['hypothesis']}")
        for column, detection in zip(st.columns(2), detail["detections"]):
            column.subheader("Réseau" if detection["branch"] == "network" else "Procédé")
            column.metric("Score", f"{detection['score']:.3f}")
            column.dataframe(detection["explanations"], use_container_width=True, hide_index=True)
        st.subheader("Chronologie des preuves")
        table(detail["timeline"], ["ts", "branch", "source", "src", "function", "pressure", "level", "pump"])

else:
    st.subheader("Ablation sur les anomalies S1 à S3")
    report = fetch("/evaluation")
    st.dataframe(pd.DataFrame(report["ablation_any_anomaly"]).T, use_container_width=True)
    st.subheader("Résultats par scénario")
    st.dataframe(pd.DataFrame(report["alerts_by_scenario"]).T, use_container_width=True)
    if latency := report.get("latency"):
        st.metric("Délai moyen sur rejeu cadencé", f"{latency['mean_seconds']:.2f} s")
        st.caption(f"{len(latency['samples_seconds'])} épisodes synthétiques S3 · API et SQLite locales")
    incidents = pd.DataFrame(fetch("/incidents"))
    st.download_button("Exporter les incidents", incidents.to_csv(index=False), "incidents.csv", "text/csv")
