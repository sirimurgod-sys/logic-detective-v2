import csv
import json
from pathlib import Path

import pytest

from circuitcheck.innovation.fault_models import (
    FaultDescriptor, FaultHypothesis, generate_stuck_at_hypotheses
)
from circuitcheck.innovation.multi_fault import MultiFaultConfig, build_multi_fault_candidates
from circuitcheck.innovation.tester_log import load_tester_csv, TesterLogError
from circuitcheck.innovation.evaluation import DiagnosisMetrics, compare_metrics
from circuitcheck.innovation.visualization_events import AFTSEventQueue


def test_stuck_at_catalogue_has_both_polarities():
    items = generate_stuck_at_hypotheses(["n1", "n2"])
    assert len(items) == 4
    assert {h.faults[0].value for h in items} == {0, 1}


def test_bounded_two_fault_generation():
    items = build_multi_fault_candidates(
        ["a", "b", "c"], config=MultiFaultConfig(max_simultaneous_faults=2, max_hypotheses=100)
    )
    assert any(len(h.faults) == 2 for h in items)
    assert all(len({f.site for f in h.faults}) == len(h.faults) for h in items)


def test_generation_budget_is_respected():
    items = generate_stuck_at_hypotheses(["a", "b", "c"], max_simultaneous_faults=2,
                                         max_hypotheses=3)
    assert len(items) == 3


def test_fault_descriptor_rejects_invalid_bit():
    with pytest.raises(ValueError):
        FaultDescriptor("n1", "stuck_at", 2)


def test_tester_log_import(tmp_path):
    path = tmp_path / "tester.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["test_id", "vector_json", "outputs_json"])
        writer.writeheader()
        writer.writerow({"test_id": "T1", "vector_json": json.dumps({"A": 0}),
                         "outputs_json": json.dumps({"Y": 1})})
    records = load_tester_csv(path)
    assert records[0].vector == {"A": 0}
    assert records[0].outputs == {"Y": 1}


def test_tester_log_rejects_bad_bits(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text('test_id,vector_json,outputs_json\\nT1,"{""A"":2}","{""Y"":1}"\\n')
    with pytest.raises(TesterLogError):
        load_tester_csv(path)


def test_metrics_comparison():
    a = DiagnosisMetrics("batch", "ok", True, 10, 20, 1, 0, 1.2)
    b = DiagnosisMetrics("AFTS", "ok", True, 6, 30, 1, 3, 0.9)
    result = compare_metrics(a, b)
    assert result["comparison"]["test_execution_savings"] == 4


def test_event_queue_round_trip():
    class Event:
        def __init__(self):
            self.kind = "iteration"
    # dataclass payload is the supported AFTSEvent path; plain dict is also accepted.
    queue = AFTSEventQueue()
    queue.publish({"kind": "iteration", "iteration": 1, "remaining_labels": ("h1",),
                   "eliminated_labels": (), "actual_outputs": (("Y", True),),
                   "predicted_partition_sizes": (1, 1)})
    assert queue.get_nowait()["actual_outputs"] == {"Y": True}
