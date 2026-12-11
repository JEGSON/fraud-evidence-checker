"""Audit and split the public ULB credit-card transaction benchmark."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
DEFAULT_DATA = HERE / "data" / "creditcard.csv"
FEATURES = [*(f"V{i}" for i in range(1, 29)), "Amount"]
COLUMNS = ["Time", *FEATURES, "Class"]
DATASET_RELEASE = "https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud"
CSV_MIRROR = "https://storage.googleapis.com/download.tensorflow.org/data/creditcard.csv"


def class_counts(labels):
    positives = int(labels.sum())
    return {
        "rows": len(labels),
        "positive": positives,
        "negative": len(labels) - positives,
        "positive_rate": positives / len(labels),
    }


def load_and_split(path):
    with path.open("rb") as source:
        fingerprint = hashlib.file_digest(source, "sha256").hexdigest()
    raw = pd.read_csv(path, float_precision="round_trip")
    if list(raw.columns) != COLUMNS:
        raise ValueError("Expected the published ULB CSV schema with Time and Class.")
    if (len(raw), int(raw["Class"].sum())) != (284_807, 492):
        raise ValueError("Expected the full benchmark with 284,807 rows and 492 positives.")
    missing = {name: int(count) for name, count in raw.isna().sum().items()}
    if any(missing.values()) or not np.isfinite(raw.to_numpy()).all():
        raise ValueError(f"The benchmark contains missing or non-finite values. Missing counts: {missing}")
    if set(raw["Class"].unique()) != {0, 1} or raw["Amount"].lt(0).any():
        raise ValueError("Expected binary labels and non-negative transaction amounts.")

    ordered = raw.sort_values("Time", kind="stable")
    repeated_inputs = ordered.duplicated(subset=FEATURES, keep=False)
    conflicting_inputs = (
        ordered.loc[repeated_inputs]
        .groupby(FEATURES, sort=False)["Class"].nunique().gt(1).sum()
    )
    # Keep the earliest copy by predictor values alone, without looking at labels.
    clean = ordered.drop_duplicates(subset=FEATURES, keep="first").reset_index(drop=True)
    times = clean["Time"].to_numpy()
    train_end = int(np.searchsorted(times, times[int(len(clean) * 0.60)], side="left"))
    validation_end = int(np.searchsorted(times, times[int(len(clean) * 0.80)], side="left"))
    splits = {
        "train": clean.iloc[:train_end],
        "validation": clean.iloc[train_end:validation_end],
        "test": clean.iloc[validation_end:],
    }

    audit = {
        "release_url": DATASET_RELEASE,
        "csv_mirror_url": CSV_MIRROR,
        "sha256": fingerprint,
        "raw": class_counts(raw["Class"]),
        "missing_by_column": missing,
        "exact_duplicate_rows_beyond_first": int(raw.duplicated().sum()),
        "duplicate_predictor_rows_removed": len(raw) - len(clean),
        "positive_rows_removed": int(raw["Class"].sum() - clean["Class"].sum()),
        "predictor_groups_with_conflicting_labels": int(conflicting_inputs),
        "deduplicated": class_counts(clean["Class"]),
        "split_method": "Chronological 60/20/20 by retained row count; a timestamp is never split.",
        "splits": {
            name: {
                **class_counts(frame["Class"]),
                "first_time_seconds": float(frame["Time"].iloc[0]),
                "last_time_seconds": float(frame["Time"].iloc[-1]),
            }
            for name, frame in splits.items()
        },
    }
    return splits, audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=HERE / "evidence" / "data-audit.json")
    args = parser.parse_args()
    _, audit = load_and_split(args.data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, indent=2))
