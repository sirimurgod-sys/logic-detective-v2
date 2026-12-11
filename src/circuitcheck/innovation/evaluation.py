"""Repeatable comparison metrics for batch diagnosis and AFTS experiments."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Iterable
import json
from pathlib import Path


@dataclass(frozen=True)
class DiagnosisMetrics:
    method: str
    status: str
    identified_correctly: bool | None
    actual_test_executions: int
    prediction_evaluations: int
    remaining_hypotheses: int
    iterations: int
    elapsed_seconds: float | None = None


def metrics_from_afts(result: Any, *, method: str = "AFTS",
                      true_label: str | None = None,
                      elapsed_seconds: float | None = None) -> DiagnosisMetrics:
    survivor_labels = [getattr(h, "label", str(h)) for h in result.remaining_hypotheses]
    correct = None if true_label is None else (
        len(survivor_labels) == 1 and survivor_labels[0] == true_label
    )
    return DiagnosisMetrics(
        method=method,
        status=str(result.status),
        identified_correctly=correct,
        actual_test_executions=int(result.actual_executions),
        prediction_evaluations=int(result.prediction_evaluations),
        remaining_hypotheses=len(result.remaining_hypotheses),
        iterations=len(result.iterations),
        elapsed_seconds=elapsed_seconds,
    )


def compare_metrics(*records: DiagnosisMetrics) -> dict[str, Any]:
    """Return a JSON-serializable side-by-side result; no metric is fabricated."""
    return {
        "records": [asdict(record) for record in records],
        "comparison": {
            "test_execution_savings": _difference(records, "actual_test_executions"),
            "prediction_evaluation_difference": _difference(records, "prediction_evaluations"),
            "elapsed_time_difference_seconds": _difference(records, "elapsed_seconds"),
        },
        "notes": [
            "Compare methods on the same circuit, injected fault and initial evidence.",
            "A sampled test pool does not establish formal equivalence.",
            "Report elapsed time only when measured with the same timing method.",
        ],
    }


def _difference(records: Iterable[DiagnosisMetrics], field: str):
    items = list(records)
    if len(items) < 2:
        return None
    first, second = getattr(items[0], field), getattr(items[1], field)
    if first is None or second is None:
        return None
    return first - second


def write_metrics_json(report: dict[str, Any], path: str | Path) -> None:
    Path(path).write_text(json.dumps(report, indent=2), encoding="utf-8")
