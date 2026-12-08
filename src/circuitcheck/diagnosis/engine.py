"""Integrated lightweight diagnosis workflow over Stage 2 comparison evidence."""
from dataclasses import dataclass
from collections.abc import Iterable
from circuitcheck.core import Circuit
from circuitcheck.simulation import TestVector, CircuitSimulator, compare_circuits
from .cpt import CPTResult, run_cpt
from .hypotheses import FaultHypothesis, generate_gate_substitution_hypotheses
from .distinguishing_vectors import DistinguishingVectorResult, generate_distinguishing_vectors
from .ranking import GateRanking, rank_gates


@dataclass(frozen=True, slots=True)
class HypothesisAssessment:
    hypothesis: FaultHypothesis
    consistent_with_observations: bool
    supporting_vectors: int
    contradicted_vectors: int


@dataclass(frozen=True, slots=True)
class DiagnosisResult:
    comparison: object
    cpt: CPTResult
    rankings: tuple[GateRanking, ...]
    hypotheses: tuple[FaultHypothesis, ...]
    distinguishing: DistinguishingVectorResult
    assessments: tuple[HypothesisAssessment, ...]

    @property
    def remaining_hypotheses(self) -> tuple[FaultHypothesis, ...]:
        return tuple(a.hypothesis for a in self.assessments if a.consistent_with_observations)


def diagnose(reference: Circuit, faulty: Circuit, vectors: Iterable[TestVector], *,
             max_vectors: int = 65_536, max_distinguishing_vectors: int | None = None) -> DiagnosisResult:
    """Run detect → structural trace/intersection → rank → distinguish → assess."""
    vector_list = tuple(vectors)
    comparison = compare_circuits(reference, faulty, vector_list)
    cpt = run_cpt(reference, comparison)
    suspects = cpt.intersection_gates or cpt.suspect_gates
    rankings = rank_gates(reference, suspects)
    ordered_suspects = tuple(item.gate for item in rankings)
    hypotheses = generate_gate_substitution_hypotheses(reference, ordered_suspects)
    distinguishing = generate_distinguishing_vectors(
        reference, hypotheses, max_vectors=max_vectors,
        max_results=max_distinguishing_vectors)
    observations = []
    observed_vectors = list(vector_list)
    seen_assignments = {v.assignments for v in observed_vectors}
    for item in distinguishing.vectors:
        if item.vector.assignments not in seen_assignments:
            observed_vectors.append(item.vector)
            seen_assignments.add(item.vector.assignments)
    for observed_vector in observed_vectors:
        actual = CircuitSimulator.simulate(faulty, observed_vector.as_dict()).output_values
        observations.append((observed_vector, dict(actual)))
    assessments = []
    for hypothesis in hypotheses:
        candidate = hypothesis.apply(reference)
        support = contradictions = 0
        for vector, actual in observations:
            predicted = CircuitSimulator.simulate(candidate, vector.as_dict()).output_values
            if dict(predicted) == actual:
                support += 1
            else:
                contradictions += 1
        assessments.append(HypothesisAssessment(hypothesis, contradictions == 0, support, contradictions))
    return DiagnosisResult(comparison, cpt, rankings, hypotheses, distinguishing,
                           tuple(assessments))
