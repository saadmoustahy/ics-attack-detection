"""Comparaison Random Forest, XGBoost et autoencodeur LSTM sur données synthétiques."""

import json

import joblib
import numpy as np
import torch
import xgboost as xgb
from torch import nn
from sklearn.ensemble import RandomForestClassifier

from ics.dataset import SCENARIOS, windows
from ics.features import network_features
from ics.models import MODEL_DIR, metrics

VARIABLES = ("level", "pressure", "flow", "pump", "valve")


class SequenceAutoencoder(nn.Module):
    def __init__(self, width=12):
        super().__init__()
        self.encoder = nn.LSTM(len(VARIABLES), width, batch_first=True)
        self.decoder = nn.LSTM(width, width, batch_first=True)
        self.output = nn.Linear(width, len(VARIABLES))

    def forward(self, sequence):
        _, (hidden, _) = self.encoder(sequence)
        context = hidden[-1].unsqueeze(1).expand(-1, sequence.shape[1], -1)
        decoded, _ = self.decoder(context)
        return self.output(decoded)


def network_experiment():
    plan = ["S0", "S1", "S0", "S2", "S0", "S3"] * 40
    development = list(windows(plan, 1_790_000_000, seed=83))
    baseline = list(windows(["S0"] * 300 + ["S0", "S1", "S0", "S2", "S0", "S3"] * 15, 1_800_000_000))
    rows = development + baseline[300:]
    features = [network_features(row["network"]) for row in rows]
    names = list(features[0])
    vectors = np.array([list(row.values()) for row in features])
    labels = np.array([SCENARIOS[row["scenario"]][0] for row in rows])
    truth = labels[240:]
    forest = RandomForestClassifier(n_estimators=100, max_depth=4, random_state=42, n_jobs=1)
    forest.fit(vectors[:180], labels[:180])
    validation_scores = forest.predict_proba(vectors[180:240])[:, 1]
    thresholds = sorted({0.5, *validation_scores})
    threshold = max(thresholds, key=lambda candidate: (
        metrics(labels[180:240], validation_scores >= candidate, validation_scores)["f1"], -abs(candidate - 0.5),
    ))
    rf_scores = forest.predict_proba(vectors[240:])[:, 1]
    joblib.dump({"model": forest, "features": names, "threshold": threshold}, MODEL_DIR / "random_forest.joblib")
    training = xgb.DMatrix(vectors[:180], label=labels[:180], feature_names=names)
    validation = xgb.DMatrix(vectors[180:240], label=labels[180:240], feature_names=names)
    test = xgb.DMatrix(vectors[240:], feature_names=names)
    model = xgb.train({"objective": "binary:logistic", "max_depth": 2, "eta": 0.2, "seed": 42, "nthread": 1},
                      training, num_boost_round=40, evals=[(validation, "validation")],
                      early_stopping_rounds=6, verbose_eval=False)
    model = model[:model.best_iteration + 1]
    model.save_model(MODEL_DIR / "xgboost.json")
    scores = model.predict(test)
    contributions = model.predict(test, pred_contribs=True)
    example = int(np.argmax(scores))
    return {
        "random_forest": {"metrics": metrics(truth, rf_scores >= threshold, rf_scores), "split": [180, 60, 90],
                          "threshold": float(threshold),
                          "feature_importances": dict(zip(names, map(float, forest.feature_importances_)))},
        "xgboost": {"metrics": metrics(truth, scores >= 0.5, scores), "split": [180, 60, 90],
                    "threshold": 0.5, "example_tree_shap_log_odds": dict(zip(names, map(float, contributions[example][:-1])))},
    }


def physical_experiment():
    torch.manual_seed(42)
    torch.set_num_threads(2)
    plan = ["S0"] * 300 + ["S0", "S1", "S0", "S2", "S0", "S3"] * 15
    rows = list(windows(plan, 1_800_000_000))
    array = np.array([[[event[name] for name in VARIABLES] for event in row["physical"]] for row in rows],
                     dtype=np.float32)
    center = array[:220].mean(axis=(0, 1))
    scale = np.maximum(array[:220].std(axis=(0, 1)), 0.05)
    vectors = torch.from_numpy((array - center) / scale)
    training = vectors[:220]
    model = SequenceAutoencoder()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.005)
    for _ in range(40):
        for indices in torch.randperm(len(training)).split(32):
            batch = training[indices]
            optimizer.zero_grad()
            loss = nn.functional.mse_loss(model(batch), batch)
            loss.backward()
            optimizer.step()
    model.eval()
    with torch.inference_mode():
        residuals = ((model(vectors[220:]) - vectors[220:]) ** 2).mean(dim=1).numpy()
    scores = residuals.mean(axis=1)
    threshold = float(np.quantile(scores[:80], 0.99))
    test = scores[80:]
    truth = [SCENARIOS[row["scenario"]][1] for row in rows[300:]]
    example = int(np.argmax(test))
    torch.save({"state_dict": model.state_dict(), "center": center.tolist(), "scale": scale.tolist(),
                "threshold": threshold}, MODEL_DIR / "lstm_autoencoder.pt")
    return {"metrics": metrics(truth, test > threshold, test), "split": [220, 80, 90],
            "threshold": threshold, "example_mean_squared_error": dict(zip(VARIABLES, map(float, residuals[80 + example])))}


if __name__ == "__main__":
    MODEL_DIR.mkdir(exist_ok=True, parents=True)
    report = {"source": "synthetic", **network_experiment(), "lstm_autoencoder": physical_experiment()}
    output = json.dumps(report, indent=2)
    (MODEL_DIR / "advanced-evaluation.json").write_text(output, encoding="utf-8")
    print(output)
