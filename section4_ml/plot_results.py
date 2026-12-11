"""Draw the held-out precision–recall figure from saved aggregate results."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


EVIDENCE = Path(__file__).resolve().parent / "evidence"


def plot():
    metrics = json.loads((EVIDENCE / "metrics.json").read_text())
    curve = np.loadtxt(EVIDENCE / "precision-recall.csv", delimiter=",", skiprows=1)
    result = metrics["test_logistic"]
    prevalence = metrics["test_positive_rate"]
    fig, ax = plt.subplots(figsize=(8.5, 5.1))
    fig.subplots_adjust(left=0.12, right=0.965, top=0.83, bottom=0.16)
    fig.text(0.12, 0.955, "Precision and recall on the held-out test set",
             fontsize=17, fontweight="bold", color="#173349")
    fig.text(0.12, 0.904, f"{result['n']:,} transactions  •  {result['positive']} observed frauds",
             fontsize=10.5, color="#395368")
    ax.step(curve[::-1, 0], curve[::-1, 1], where="pre", color="#1C5A87", lw=2,
            label=f"Logistic regression, AP {result['average_precision']:.3f}")
    ax.axhline(prevalence, color="#536574", ls="--", lw=1.5,
               label=f"No-skill baseline, AP {prevalence:.4f}")
    ax.scatter(result["recall"], result["precision"], s=65, color="#B74917",
               zorder=5, label=f"Validation threshold {metrics['threshold']:.3f}")
    ax.set(xlabel="Recall", ylabel="Precision", xlim=(0, 1.01), ylim=(-0.014, 1.03))
    ax.set_yticks(np.linspace(0, 1, 6))
    ax.grid(alpha=0.18)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="upper right", framealpha=0.97, fontsize=9)
    fig.savefig(EVIDENCE / "precision-recall.png", dpi=210, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    plot()
