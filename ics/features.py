"""Caractéristiques calculées de façon identique en entraînement et en production."""

from statistics import mean

WINDOW = 10
HYBRID_THRESHOLD = 0.72
ASSET = "plc-water-01"
READ_FUNCTIONS = {"read_coils", "read_input_registers", "read_holding_registers", "read_discrete_inputs"}


def network_features(events):
    requests = [event for event in events if event["kind"] == "request"]
    return {
        "requests": len(requests),
        "clients": len({event["src"] for event in requests}),
        "functions": len({event["function"] for event in requests}),
        "other_ratio": sum(event["function"] not in READ_FUNCTIONS for event in requests) / max(1, len(requests)),
        "exceptions": sum(bool(event.get("exception")) for event in events),
    }


def physical_features(events):
    ordered = sorted(events, key=lambda event: event["ts"])
    pressures = [event["pressure"] for event in ordered if event["pressure"] is not None]
    levels = [event["level"] for event in ordered if event["level"] is not None]
    flows = [event["flow"] for event in ordered if event["flow"] is not None]
    residuals = [
        abs(event["pressure"] - (0.8 + 0.012 * event["level"] + 0.65 * event["pump"]))
        for event in ordered if event["pressure"] is not None and event["level"] is not None
    ]
    return {
        "level_span": max(levels) - min(levels) if levels else 0,
        "pressure_span": max(pressures) - min(pressures) if pressures else 0,
        "flow_span": max(flows) - min(flows) if flows else 0,
        "pressure_residual": mean(residuals) if residuals else 0,
        "missing_ratio": 1 - (len(levels) + len(pressures) + len(flows)) / (3 * len(ordered)),
        "alarm_ratio": mean(bool(event.get("alarm")) for event in ordered),
    }


FEATURES = {"network": network_features, "physical": physical_features}


def hybrid_score(network, physical, proximity):
    return 0.4 * network + 0.4 * physical + 0.2 * proximity
