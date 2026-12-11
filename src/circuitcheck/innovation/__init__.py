"""Optional innovation extensions for The Logic Detective."""
from .fault_models import FaultDescriptor, FaultHypothesis, generate_stuck_at_hypotheses
from .multi_fault import MultiFaultConfig, build_multi_fault_candidates
from .tester_log import TesterObservation, TesterLogError, load_tester_csv, to_afts_evidence
from .evaluation import DiagnosisMetrics, metrics_from_afts, compare_metrics, write_metrics_json
from .visualization_events import AFTSEventQueue, event_to_dict

__all__ = [
    "FaultDescriptor", "FaultHypothesis", "generate_stuck_at_hypotheses",
    "MultiFaultConfig", "build_multi_fault_candidates",
    "TesterObservation", "TesterLogError", "load_tester_csv", "to_afts_evidence",
    "DiagnosisMetrics", "metrics_from_afts", "compare_metrics", "write_metrics_json",
    "AFTSEventQueue", "event_to_dict",
]
