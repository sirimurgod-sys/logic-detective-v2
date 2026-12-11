"""Bounded multi-fault candidate generation and safe pruning utilities."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Callable, Any

from .fault_models import FaultDescriptor, FaultHypothesis, generate_stuck_at_hypotheses


@dataclass(frozen=True)
class MultiFaultConfig:
    max_simultaneous_faults: int = 2
    max_hypotheses: int = 2_000

    def __post_init__(self) -> None:
        if self.max_simultaneous_faults < 1:
            raise ValueError("max_simultaneous_faults must be >= 1")
        if self.max_hypotheses < 1:
            raise ValueError("max_hypotheses must be >= 1")


def build_multi_fault_candidates(
    candidate_sites: Iterable[str],
    *,
    config: MultiFaultConfig | None = None,
    apply_faults: Callable[[Any, tuple[FaultDescriptor, ...]], Any] | None = None,
    golden_circuit: Any = None,
) -> tuple[FaultHypothesis, ...]:
    """Create a bounded catalogue; defaults to at most two simultaneous faults."""
    cfg = config or MultiFaultConfig()
    return generate_stuck_at_hypotheses(
        candidate_sites,
        max_simultaneous_faults=cfg.max_simultaneous_faults,
        max_hypotheses=cfg.max_hypotheses,
        apply_faults=apply_faults,
        golden_circuit=golden_circuit,
    )


def filter_by_observation(
    hypotheses: Iterable[FaultHypothesis],
    *,
    vector: Any,
    actual_outputs: Any,
    predict: Callable[[FaultHypothesis, Any], Any],
) -> tuple[FaultHypothesis, ...]:
    """Keep only candidates whose predicted outputs match one measured response."""
    return tuple(h for h in hypotheses if predict(h, vector) == actual_outputs)
