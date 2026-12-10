"""Immutable data models for Adaptive Fault-Driven Test Selection (AFTS)."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Mapping

from circuitcheck.core import Signal
from circuitcheck.diagnosis.hypotheses import FaultHypothesis
from circuitcheck.simulation import TestVector


class AdaptiveStatus(str, Enum):
    UNIQUE = "UNIQUE"
    AMBIGUOUS = "AMBIGUOUS"
    POOL_EXHAUSTED = "POOL_EXHAUSTED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    NO_VALID_HYPOTHESES = "NO_VALID_HYPOTHESES"


@dataclass(frozen=True, slots=True)
class AdaptiveEvent:
    """A real algorithm event suitable for logs and live UI updates."""
    kind: str
    message: str
    iteration: int = 0
    vector: TestVector | None = None
    predicted_signatures: tuple[tuple[str, tuple[tuple[str, bool], ...]], ...] = ()
    actual_signature: tuple[tuple[str, bool], ...] = ()
    eliminated: tuple[str, ...] = ()
    remaining: tuple[str, ...] = ()
    selection_reason: str = ""
    candidate_vectors_evaluated: int = 0
    largest_partition: int = 0
    separated_pairs: int = 0
    estimated_prediction_cost: int = 0
    prediction_simulations: int = 0


@dataclass(frozen=True, slots=True)
class AdaptiveIteration:
    iteration: int
    vector: TestVector
    predicted_signatures: tuple[tuple[str, tuple[tuple[Signal, bool], ...]], ...]
    actual_signature: tuple[tuple[Signal, bool], ...]
    eliminated_hypotheses: tuple[FaultHypothesis, ...]
    remaining_hypotheses: tuple[FaultHypothesis, ...]
    largest_partition: int
    separated_pairs: int
    prediction_simulations: int
    candidate_vectors_evaluated: int
    estimated_prediction_cost: int
    selection_reason: str


@dataclass(frozen=True, slots=True)
class AdaptiveResult:
    status: AdaptiveStatus
    reason: str
    initial_hypotheses: tuple[FaultHypothesis, ...]
    hypotheses_after_initial_evidence: tuple[FaultHypothesis, ...]
    iterations: tuple[AdaptiveIteration, ...]
    remaining_hypotheses: tuple[FaultHypothesis, ...]
    eliminated_by_initial_evidence: tuple[FaultHypothesis, ...]
    candidate_pool_size: int
    candidate_pool_exhaustive: bool
    prediction_simulations: int
    actual_faulty_executions: int
    elapsed_seconds: float

    @property
    def executed_vectors(self) -> tuple[TestVector, ...]:
        return tuple(item.vector for item in self.iterations)

    @property
    def unique_hypothesis(self) -> FaultHypothesis | None:
        return self.remaining_hypotheses[0] if self.status is AdaptiveStatus.UNIQUE else None
