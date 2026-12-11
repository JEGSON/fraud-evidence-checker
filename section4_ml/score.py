"""Score a single eligible record locally, with an ordinary-review fallback."""

import argparse
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter_ns


DEFAULT_MODEL = Path(__file__).resolve().parent / "evidence" / "model.json"


def fallback(model_version, reason):
    return {
        "model_version": model_version,
        "score": None,
        "queue": "ordinary_review",
        "reason": reason,
    }


def score_case(record, model):
    model_version = model.get("model_version")
    try:
        names = model["feature_names"]
        if not isinstance(record, dict) or record.keys() != set(names):
            return fallback(model_version, "required_features_unavailable_or_input_schema_invalid")
        values = [record[name] for name in names]
        if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
            return fallback(model_version, "required_features_invalid")
        if record["Amount"] < 0:
            return fallback(model_version, "required_features_invalid")
        linear = model["intercept"] + math.fsum(
            (value - mean) / scale * weight
            for value, mean, scale, weight in zip(
                values, model["mean"], model["scale"], model["coefficients"], strict=True,
            )
        )
        if not math.isfinite(linear):
            raise ValueError("Non-finite model calculation.")
        exponential = math.exp(-abs(linear))
        score = 1 / (1 + exponential) if linear >= 0 else exponential / (1 + exponential)
        threshold = model["threshold"]
        if not 0 <= threshold <= 1:
            raise ValueError("Invalid scoring threshold.")
        return {
            "model_version": model_version,
            "score": score,
            "threshold": threshold,
            "queue": "priority_review" if score >= threshold else "ordinary_review",
        }
    except (KeyError, ArithmeticError, TypeError, ValueError):
        return fallback(model_version, "scoring_failed")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--benchmark", type=int, default=0, metavar="REPETITIONS")
    args = parser.parse_args()
    if args.benchmark < 0:
        parser.error("--benchmark must be non-negative")

    try:
        model = read_json(args.model)
        if not isinstance(model, dict) or not isinstance(model.get("model_version"), str):
            raise ValueError("Invalid model metadata.")
        names = model.get("feature_names")
        if not isinstance(names, list) or not names or not all(isinstance(name, str) for name in names):
            raise ValueError("Invalid model metadata.")
    except (OSError, ValueError):
        print(json.dumps(fallback(None, "scoring_model_unavailable"), indent=2))
        return

    try:
        record = read_json(args.input)
    except (OSError, ValueError):
        print(json.dumps(fallback(model["model_version"], "required_features_unavailable_or_input_schema_invalid"), indent=2))
        return

    response = score_case(record, model)
    print("Required input fields:", ", ".join(model["feature_names"]))
    print(json.dumps(response, indent=2, allow_nan=False))
    if args.benchmark and response["score"] is not None:
        samples = []
        for _ in range(args.benchmark):
            started = perf_counter_ns()
            score_case(record, model)
            samples.append((perf_counter_ns() - started) / 1_000_000)
        p95 = sorted(samples)[math.ceil(len(samples) * 0.95) - 1]
        print(
            f"Local in-process scoring only, {len(samples)} warmed calls, "
            f"median={median(samples):.6f} ms, p95={p95:.6f} ms"
        )


if __name__ == "__main__":
    main()
