"""Integration adapter from existing Stage 2/3 results into AFTS."""
from __future__ import annotations
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from circuitcheck.core import Circuit
from circuitcheck.diagnosis.cpt import CPTResult, run_cpt
from circuitcheck.diagnosis.hypotheses import FaultHypothesis, generate_gate_substitution_hypotheses
from circuitcheck.diagnosis.ranking import GateRanking, rank_gates
from circuitcheck.simulation import CircuitComparisonResult, TestVector, compare_circuits
from .engine import run_afts
from .models import AdaptiveEvent, AdaptiveResult


@dataclass(frozen=True, slots=True)
class AdaptiveDiagnosisResult:
    """Combined Stage 2/3 evidence and adaptive diagnosis, without altering legacy APIs."""
    comparison: CircuitComparisonResult
    cpt: CPTResult
    rankings: tuple[GateRanking, ...]
    hypotheses: tuple[FaultHypothesis, ...]
    adaptive: AdaptiveResult
    initial_vectors: tuple[TestVector, ...]

    @property
    def remaining_hypotheses(self) -> tuple[FaultHypothesis, ...]:
        return self.adaptive.remaining_hypotheses

    @property
    def training_vectors(self) -> tuple[TestVector, ...]:
        return self.initial_vectors + self.adaptive.executed_vectors


def diagnose_adaptive(
    reference: Circuit,
    faulty: Circuit,
    initial_vectors: Iterable[TestVector],
    *,
    candidate_vectors: Iterable[TestVector] | None = None,
    max_candidate_vectors: int = 65_536,
    max_tests: int = 16,
    max_prediction_simulations: int = 250_000,
    seed: int = 2026,
    on_event: Callable[[AdaptiveEvent], None] | None = None,
) -> AdaptiveDiagnosisResult:
    """Run existing Stage 2/3 preparation, then AFTS on original observations.

    Suspects are drawn from the union of failing output cones. This deliberately
    avoids treating the all-failure CPT intersection as a hard exclusion when a
    gate's effect is not observable under every failing vector.
    """
    vectors = tuple(initial_vectors)
    comparison = compare_circuits(reference, faulty, vectors)
    cpt = run_cpt(reference, comparison)
    suspects = cpt.suspect_gates
    rankings = rank_gates(reference, suspects)
    ordered = tuple(item.gate for item in rankings)
    hypotheses = generate_gate_substitution_hypotheses(reference, ordered)
    adaptive = run_afts(reference, faulty, hypotheses, vectors,
        candidate_vectors=candidate_vectors,
        max_candidate_vectors=max_candidate_vectors,
        max_tests=max_tests,
        max_prediction_simulations=max_prediction_simulations,
        seed=seed, on_event=on_event)
    return AdaptiveDiagnosisResult(comparison, cpt, rankings, hypotheses,
                                   adaptive, vectors)
