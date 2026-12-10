"""Adaptive fault-driven diagnostic test selection."""
from .engine import run_afts
from .models import AdaptiveEvent, AdaptiveIteration, AdaptiveResult, AdaptiveStatus
from .selection_strategy import PartitionScore, score_partition

__all__ = ["run_afts", "AdaptiveEvent", "AdaptiveIteration", "AdaptiveResult",
           "AdaptiveStatus", "PartitionScore", "score_partition"]
from .integration import AdaptiveDiagnosisResult, diagnose_adaptive
__all__ += ["AdaptiveDiagnosisResult", "diagnose_adaptive"]
