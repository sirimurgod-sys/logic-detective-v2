"""Failure-driven structural tracing and suspect intersection."""
from dataclasses import dataclass
from collections.abc import Iterable

from circuitcheck.core import Circuit, Gate, Signal
from circuitcheck.simulation.comparison import CircuitComparisonResult
from circuitcheck.simulation.vectors import TestVector
from circuitcheck.tracing import Backtracer


@dataclass(frozen=True, slots=True)
class FailureTrace:
    vector: TestVector
    mismatching_outputs: tuple[Signal, ...]
    gates: tuple[Gate, ...]


@dataclass(frozen=True, slots=True)
class CPTResult:
    """Structural critical-path candidates; not a proof of fault causality."""
    traces: tuple[FailureTrace, ...]
    suspect_gates: tuple[Gate, ...]
    intersection_gates: tuple[Gate, ...]


def run_cpt(circuit: Circuit, comparison: CircuitComparisonResult) -> CPTResult:
    """Trace each failed case from mismatching POs and intersect per-case cones."""
    tracer = Backtracer(circuit)
    traces: list[FailureTrace] = []
    per_case: list[set[Gate]] = []
    ordered_union: list[Gate] = []
    for case in comparison.failed_cases:
        gates: list[Gate] = []
        seen: set[Gate] = set()
        for output in case.mismatching_outputs:
            for gate in tracer.trace_output(output).gates:
                if gate not in seen:
                    seen.add(gate)
                    gates.append(gate)
        per_case.append(seen)
        for gate in gates:
            if gate not in ordered_union:
                ordered_union.append(gate)
        traces.append(FailureTrace(case.vector, case.mismatching_outputs, tuple(gates)))
    intersection = set.intersection(*per_case) if per_case else set()
    return CPTResult(tuple(traces), tuple(ordered_union),
                     tuple(g for g in ordered_union if g in intersection))


def intersect_suspects(cpt_results: Iterable[CPTResult]) -> tuple[Gate, ...]:
    """Intersect the per-run CPT suspect sets, preserving first-result order."""
    results = tuple(cpt_results)
    if not results:
        return ()
    common = set(results[0].suspect_gates)
    for result in results[1:]:
        common.intersection_update(result.suspect_gates)
    return tuple(g for g in results[0].suspect_gates if g in common)
