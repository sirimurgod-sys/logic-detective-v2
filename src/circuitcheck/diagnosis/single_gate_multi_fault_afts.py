"""Combined tester-log filtering and AFTS for same-gate pin faults."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from circuitcheck.core import Circuit
from circuitcheck.innovation.tester_log import TesterObservation
from circuitcheck.simulation import TestVector
from .single_gate_multi_fault import (
    SingleGateMultiFaultDiagnosis,
    diagnose_single_gate_multi_fault,
)
from circuitcheck.adaptive.gate_pin_fault_afts import (
    GatePinAFTSRecommendation,
    recommend_next_gate_pin_fault_test,
)


@dataclass(frozen=True, slots=True)
class SingleGateMultiFaultAFTSResult:
    diagnosis: SingleGateMultiFaultDiagnosis
    recommendation: GatePinAFTSRecommendation


def diagnose_single_gate_multi_fault_with_afts(
    reference: Circuit,
    observations: Iterable[TesterObservation],
    gate_output: str,
    *,
    max_simultaneous_faults: int = 2,
    max_hypotheses: int = 10_000,
    candidate_vectors: Iterable[TestVector] | None = None,
    max_candidate_vectors: int = 65_536,
    max_prediction_simulations: int = 250_000,
    seed: int = 2026,
) -> SingleGateMultiFaultAFTSResult:
    """Run same-gate pin-fault diagnosis, then recommend the next tester vector."""
    records = tuple(observations)
    diagnosis = diagnose_single_gate_multi_fault(
        reference, records, gate_output,
        max_simultaneous_faults=max_simultaneous_faults,
        max_hypotheses=max_hypotheses,
    )
    previously_tested = tuple(
        # Rebuild vectors using the circuit's canonical Signal objects.
        TestVector.from_mapping({
            signal: bool(item.vector[signal.name])
            for signal in reference.primary_inputs
        })
        for item in records
    )
    recommendation = recommend_next_gate_pin_fault_test(
        reference,
        diagnosis.remaining_hypotheses,
        previously_tested,
        candidate_vectors=candidate_vectors,
        max_candidate_vectors=max_candidate_vectors,
        max_prediction_simulations=max_prediction_simulations,
        seed=seed,
    )
    return SingleGateMultiFaultAFTSResult(diagnosis, recommendation)
