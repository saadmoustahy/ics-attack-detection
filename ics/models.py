"""Entraînement chronologique, explications et mesures d'ablation."""

import json
import os
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import auc, confusion_matrix, f1_score, precision_recall_curve, precision_score, recall_score

from ics.dataset import SCENARIOS, windows
from ics.features import FEATURES, HYBRID_THRESHOLD, WINDOW, hybrid_score

MODEL_DIR = Path(os.environ.get("ICS_MODEL_DIR", "artifacts"))
VERSION = "iforest-v3"


def assess(models, branch, features):
    model = models[branch]
    vector = np.array(list(features.values()), dtype=float)
    raw = float(-model["forest"].score_samples([vector])[0])
    delta = abs(vector - model["median"]) / model["scale"]
    evidence = [
        {"feature": name, "observed": float(vector[index]), "baseline": float(model["median"][index]),
         "distance": round(float(delta[index]), 3)}
        for index, name in enumerate(features)
    ]
    evidence.sort(key=lambda row: row["distance"], reverse=True)
    # A value outside the nominal training range remains visible for constant features.
    score = max(raw / model["threshold"] * 0.5, float(max(delta)) / 12)
    return {"score": round(min(1.0, score), 5), "anomaly": score > 0.5,
            "version": VERSION, "threshold": 0.5, "explanations": evidence[:3]}


def fit(rows, validation):
    models = {}
    for branch, convert in FEATURES.items():
        train = np.array([list(convert(row[branch]).values()) for row in rows])
        val = np.array([list(convert(row[branch]).values()) for row in validation])
        forest = IsolationForest(n_estimators=100, random_state=42, n_jobs=1).fit(train)
        threshold = float(np.quantile(-forest.score_samples(val), 0.99))
        floor = [2, 1, 1, 0.1, 1] if branch == "network" else [1.2, 0.18, 0.12, 0.11, 0.05, 0.05]
        median = np.median(train, axis=0)
        scale = np.maximum(np.quantile(abs(train - median), 0.95, axis=0), floor)
        models[branch] = {"forest": forest, "threshold": threshold, "median": median, "scale": scale}
    return models


def metrics(truth, predicted, scores):
    tn, fp, fn, tp = confusion_matrix(truth, predicted, labels=[False, True]).ravel()
    precision, recall, _ = precision_recall_curve(truth, scores)
    return {"accuracy": (tn + tp) / max(1, tn + fp + fn + tp),
            "precision": precision_score(truth, predicted, zero_division=0),
            "recall": recall_score(truth, predicted, zero_division=0),
            "f1": f1_score(truth, predicted, zero_division=0),
            "pr_auc": auc(recall, precision), "false_positive_rate": fp / max(1, fp + tn),
            "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}


def train():
    plan = ["S0"] * 220 + ["S0"] * 80 + ["S0", "S1", "S0", "S2", "S0", "S3"] * 15
    rows = list(windows(plan, 1_800_000_000))
    training, validation, test = rows[:220], rows[220:300], rows[300:]
    models = fit(training, validation)
    scores = {branch: [] for branch in (*FEATURES, "either", "hybrid")}
    flags = {branch: [] for branch in scores}
    truth = {branch: [] for branch in scores}
    scenarios = {scenario: {branch: 0 for branch in scores} | {"windows": 0} for scenario in SCENARIOS}
    for row in test:
        results = {branch: assess(models, branch, convert(row[branch])) for branch, convert in FEATURES.items()}
        sn, sp = (results[branch]["score"] for branch in FEATURES)
        network, physical = (results[branch]["anomaly"] for branch in FEATURES)
        hybrid = hybrid_score(sn, sp, 1.0)
        expected_network, expected_physical = SCENARIOS[row["scenario"]]
        for branch, score, flag, expected in (
            ("network", sn, network, expected_network), ("physical", sp, physical, expected_physical),
            ("either", max(sn, sp), network or physical, expected_network or expected_physical),
            ("hybrid", hybrid, network and physical and hybrid >= HYBRID_THRESHOLD,
             expected_network and expected_physical),
        ):
            scores[branch].append(score)
            flags[branch].append(flag)
            truth[branch].append(expected)
            scenarios[row["scenario"]][branch] += int(flag)
        scenarios[row["scenario"]]["windows"] += 1
    report = {
        "version": VERSION, "seed": 42, "window_seconds": WINDOW,
        "chronological_split": {"train": len(training), "validation": len(validation), "test": len(test)},
        "metrics": {branch: metrics(truth[branch], flags[branch], scores[branch]) for branch in scores},
        "ablation_any_anomaly": {branch: metrics(truth["either"], flags[branch], scores[branch])
                                 for branch in scores},
        "alerts_by_scenario": scenarios,
        "hybrid_evaluation": {"scope": "same_window", "threshold": HYBRID_THRESHOLD},
        "window_close_latency_seconds": WINDOW,
    }
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(models, MODEL_DIR / f"{VERSION}.joblib")
    (MODEL_DIR / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def load_models():
    path = MODEL_DIR / f"{VERSION}.joblib"
    if not path.exists() or not (MODEL_DIR / "evaluation.json").exists():
        train()
    return joblib.load(path)


if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
