"""Train and evaluate the Section 4 review-priority classifier."""

import argparse
import hashlib
from importlib.metadata import version
import json
import platform
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, precision_recall_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from dataset import DEFAULT_DATA, FEATURES, HERE, load_and_split


SEED = 7333


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def operating_point(y, predicted):
    tn, fp, fn, tp = map(int, confusion_matrix(y, predicted, labels=[0, 1]).ravel())
    return {
        "n": tn + fp + fn + tp,
        "positive": fn + tp,
        "negative": tn + fp,
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0,
        "false_positive_rate": fp / (tn + fp) if tn + fp else None,
        "false_negative_rate": fn / (tp + fn) if tp + fn else None,
        "priority_count": tp + fp,
        "ordinary_count": tn + fn,
    }


def select_threshold(y_validation, validation_scores):
    precision, recall, candidates = precision_recall_curve(y_validation, validation_scores)
    total = precision[:-1] + recall[:-1]
    f1 = np.divide(
        2 * precision[:-1] * recall[:-1], total,
        out=np.zeros_like(candidates), where=total > 0,
    )
    # If F1 ties, take the higher threshold, which sends fewer records to priority.
    return float(candidates[np.flatnonzero(f1 == f1.max())[-1]])


def train(data, output, example_path):
    splits, audit = load_and_split(data)
    training, validation, test = (splits[name] for name in ("train", "validation", "test"))
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=SEED))
    baseline = DummyClassifier(strategy="prior")

    with threadpool_limits(limits=1):
        model.fit(training[FEATURES], training["Class"])
        baseline.fit(training[FEATURES], training["Class"])
        validation_scores = model.predict_proba(validation[FEATURES])[:, 1]
        threshold = select_threshold(validation["Class"], validation_scores)

        # Model, preprocessing and threshold are fixed before the test is scored.
        test_scores = model.predict_proba(test[FEATURES])[:, 1]
        baseline_scores = baseline.predict_proba(test[FEATURES])[:, 1]

    scaler = model.named_steps["standardscaler"]
    classifier = model.named_steps["logisticregression"]
    parameters = {
        "feature_names": FEATURES,
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "coefficients": classifier.coef_[0].tolist(),
        "intercept": float(classifier.intercept_[0]),
        "threshold": threshold,
        "dataset_sha256": audit["sha256"],
        "seed": SEED, 
    }
    digest = hashlib.sha256(json.dumps(parameters, sort_keys=True).encode()).hexdigest()
    parameters["model_version"] = f"ulb-logreg-v1-{digest[:12]}"

    label = test["Class"].to_numpy()
    priority = test_scores >= threshold
    baseline_result = operating_point(label, np.zeros(len(test), dtype=bool))
    baseline_result["average_precision"] = float(average_precision_score(label, baseline_scores))
    baseline_result["constant_training_prior"] = float(baseline.class_prior_[1])
    model_result = operating_point(label, priority)
    model_result["average_precision"] = float(average_precision_score(label, test_scores))
    amount_cutoff = float(training["Amount"].median())
    low_amount = test["Amount"].le(amount_cutoff).to_numpy()
    sample_index = len(test) // 2
    sample = test[FEATURES].iloc[sample_index]
    metrics = {
        "model_version": parameters["model_version"],
        "threshold": threshold,
        "threshold_rule": "Maximum validation F1; use the higher threshold on ties.",
        "validation": operating_point(validation["Class"], validation_scores >= threshold),
        "test_positive_rate": float(label.mean()),
        "test_baseline": baseline_result,
        "test_logistic": model_result,
        "amount_subgroups": {
            "training_median_amount": amount_cutoff,
            "at_or_below_training_median": operating_point(label[low_amount], priority[low_amount]),
            "above_training_median": operating_point(label[~low_amount], priority[~low_amount]),
        },
        "scoring_example": {
            "selection_rule": "Middle retained test row by position, independent of score and label.",
            "zero_based_test_row": sample_index,
            "observed_test_label": int(label[sample_index]),
            "model_score": float(test_scores[sample_index]),
            "queue": "priority_review" if priority[sample_index] else "ordinary_review",
        },
    }
    precision, recall, _ = precision_recall_curve(label, test_scores)

    output.mkdir(parents=True, exist_ok=True)
    example_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(example_path, {key: float(value) for key, value in sample.items()})
    write_json(output / "data-audit.json", audit)
    write_json(output / "model.json", parameters)
    write_json(output / "metrics.json", metrics)
    write_json(output / "environment.json", {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "seed": SEED,
        "numeric_library_threads_during_training": 1,
        "packages": {
            requirement.split("==")[0]: version(requirement.split("==")[0])
            for requirement in (HERE / "requirements.txt").read_text().splitlines()
            if requirement
        },
    })
    np.savetxt(
        output / "precision-recall.csv", np.column_stack((recall, precision)),
        delimiter=",", header="recall,precision", comments="",
    )
    print(json.dumps(metrics, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=HERE / "evidence")
    parser.add_argument("--example", type=Path, default=HERE / "data" / "held_out_features.json")
    args = parser.parse_args()
    train(args.data, args.output, args.example)
