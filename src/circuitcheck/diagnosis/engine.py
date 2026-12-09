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


def _assess(candidate: Circuit, observations, *, stop_at_first_contradiction: bool) -> tuple[int, int]:
    support = contradictions = 0
    for vector, actual in observations:
        predicted = CircuitSimulator.simulate(candidate, vector.as_dict()).output_values
        if dict(predicted) == actual:
            support += 1
        else:
            contradictions += 1
            if stop_at_first_contradiction:
                break
    return support, contradictions


def _observe(faulty: Circuit, vectors: Iterable[TestVector]):
    return [(vector, dict(CircuitSimulator.simulate(faulty, vector.as_dict()).output_values))
            for vector in vectors]


def _diagnose_prefiltered(reference, faulty, vector_list, comparison, cpt, rankings,
                          hypotheses, max_vectors, max_distinguishing_vectors,
                          distinguishing_candidates) -> DiagnosisResult:
    """Same answer as the default path, computed far faster.

    1. Screen every hypothesis on the observed vectors, stopping at its first
       contradiction. Almost all are rejected within a vector or two.
    2. Search for distinguishing vectors among the survivors only.
    3. Re-check the survivors on those extra vectors.

    A hypothesis rejected in step 1 would also be rejected by the default path,
    so ``remaining_hypotheses`` is identical. Only the bookkeeping differs:
    rejected hypotheses report ``contradicted_vectors == 1`` (the first one
    found) instead of the full count, and ``distinguishing`` covers survivors
    rather than every structural hypothesis.
    """
    observations = _observe(faulty, vector_list)
    circuits = {h.label: h.apply(reference) for h in hypotheses}
    support: dict[str, tuple[int, int]] = {}
    survivors = []
    for h in hypotheses:
        support[h.label] = _assess(circuits[h.label], observations, stop_at_first_contradiction=True)
        if support[h.label][1] == 0:
            survivors.append(h)
    distinguishing = generate_distinguishing_vectors(
        reference, survivors, max_vectors=max_vectors,
        max_results=max_distinguishing_vectors, candidate_vectors=distinguishing_candidates)
    seen = {v.assignments for v in vector_list}
    extra = []
    for item in distinguishing.vectors:
        if item.vector.assignments not in seen:
            seen.add(item.vector.assignments)
            extra.append(item.vector)
    extra_observations = _observe(faulty, extra)
    assessments = []
    for h in hypotheses:
        s, c = support[h.label]
        if c == 0:
            es, ec = _assess(circuits[h.label], extra_observations, stop_at_first_contradiction=False)
            s, c = s + es, ec
        assessments.append(HypothesisAssessment(h, c == 0, s, c))
    return DiagnosisResult(comparison, cpt, rankings, hypotheses, distinguishing, tuple(assessments))


def diagnose(reference: Circuit, faulty: Circuit, vectors: Iterable[TestVector], *,
             max_vectors: int = 65_536, max_distinguishing_vectors: int | None = None,
             distinguishing_candidates: Iterable[TestVector] | None = None,
             prefilter: bool = False) -> DiagnosisResult:
    """Run detect → structural trace/intersection → rank → distinguish → assess.

    ``distinguishing_candidates`` restricts the distinguishing-vector search to a
    sampled pool; use it when the input space is too large to enumerate.

    ``prefilter`` selects a much faster path with the same ``remaining_hypotheses``
    (see ``_diagnose_prefiltered`` for the bookkeeping differences).
    """
    vector_list = tuple(vectors)
    comparison = compare_circuits(reference, faulty, vector_list)
    cpt = run_cpt(reference, comparison)
    suspects = cpt.intersection_gates or cpt.suspect_gates
    rankings = rank_gates(reference, suspects)
    ordered_suspects = tuple(item.gate for item in rankings)
    hypotheses = generate_gate_substitution_hypotheses(reference, ordered_suspects)
    if prefilter:
        return _diagnose_prefiltered(
            reference, faulty, vector_list, comparison, cpt, rankings, hypotheses,
            max_vectors, max_distinguishing_vectors, distinguishing_candidates)
    distinguishing = generate_distinguishing_vectors(
        reference, hypotheses, max_vectors=max_vectors,
        max_results=max_distinguishing_vectors,
        candidate_vectors=distinguishing_candidates)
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
