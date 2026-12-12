"""Épisodes reproductibles, incluant des journaux réseau entièrement synthétiques."""

import math
import random

from ics.features import ASSET, WINDOW
from ics.plant import Plant

SCENARIOS = {
    "S0": (False, False),
    "S1": (True, False),
    "S2": (False, True),
    "S3": (True, True),
}


def windows(plan, start, seed=42):
    rng = random.Random(seed)
    plant = Plant(rng=rng)
    for index, scenario in enumerate(plan):
        epoch = start + index * WINDOW
        network_anomaly, physical_anomaly = SCENARIOS[scenario]
        physical = []
        for step in range(WINDOW):
            demand = 1 + 0.14 * math.sin((index * WINDOW + step) / 24)
            measurement = plant.step(demand=demand)
            if physical_anomaly:
                measurement["pressure"] += 1.2 + step * 0.18
            physical.append(dict(measurement, ts=epoch + step + 0.1, asset=ASSET, source="simulation"))

        network = []
        for step in range(WINDOW):
            if rng.random() < 0.035:
                continue
            for position, function in enumerate(("read_input_registers", "read_coils")):
                network.append({
                    "ts": epoch + step + 0.2 + position * 0.1,
                    "asset": ASSET, "source": "fixture", "src": "10.10.20.30", "dst": "10.10.10.10",
                    "function": function, "kind": "request", "exception": None,
                })
        if network_anomaly:
            for offset in range(28):
                network.append({
                    "ts": epoch + offset / 4 + 0.05, "asset": ASSET, "source": "fixture",
                    "src": "10.10.20.99", "dst": "10.10.10.10", "kind": "request",
                    "function": "read_input_registers", "exception": None,
                })
        yield {"ts": epoch, "scenario": scenario, "physical": physical, "network": network}
