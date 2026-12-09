"""The integrated Logic Detective pipeline.

    LOAD -> VECTORS -> DETECT -> TRACE/RANK/DISTINGUISH/DIAGNOSE -> REPAIR -> VERIFY

Each step calls the corresponding stage package unchanged; this module only
decides which vectors go where and keeps the evidence sets disjoint.
"""

import time
from pathlib import Path

from circuitcheck.core import Circuit
from circuitcheck.diagnosis import diagnose
from circuitcheck.faults import structural_differences
from circuitcheck.parser import BenchParseError, BenchParser
from circuitcheck.repair import attempt_repair
from circuitcheck.simulation import (
    CircuitComparisonError,
    CircuitComparisonResult,
    compare_circuits,
    generate_test_vectors,
)
from circuitcheck.verification import verify_repaired_circuit

from .config import PipelineConfig
from .result import (
    PipelineInputError,
    PipelineResult,
    StageRecord,
    Verdict,
    VectorUsage,
)
from .vectors import sample_vectors, split_exhaustive, vector_index, initial_detection_vectors


def load_circuit(path: str | Path) -> Circuit:
    """Parse a BENCH file, turning every failure into a readable PipelineInputError."""
    if not Path(path).is_file():
        raise PipelineInputError(f"File not found: {path}")
    try:
        return BenchParser.parse_file(path)
    except (OSError, BenchParseError, ValueError) as exc:
        raise PipelineInputError(f"Cannot read circuit '{path}': {exc}") from exc


def run_pipeline_files(
    golden_path: str | Path, faulty_path: str | Path, config: PipelineConfig | None = None,
) -> PipelineResult:
    return run_pipeline(load_circuit(golden_path), load_circuit(faulty_path), config)


def run_pipeline(
    golden: Circuit, faulty: Circuit, config: PipelineConfig | None = None,
) -> PipelineResult:
    """Detect, localise, repair and verify a fault in ``faulty`` against ``golden``."""
    cfg = config or PipelineConfig()
    stages: list[StageRecord] = []
    notes: list[str] = []

    def record(stage: str, name: str, status: str, detail: str, started: float) -> None:
        stages.append(StageRecord(stage, name, status, detail, time.perf_counter() - started))

    # ---- Stage 1: load and validate -------------------------------------------------
    started = time.perf_counter()
    _check_interfaces(golden, faulty)
    signals = tuple(golden.primary_inputs)
    width = len(signals)
    mode = "exhaustive" if width <= cfg.exhaustive_max_inputs else "sampled"
    netlist_diff = structural_differences(golden, faulty)
    record("Stage 1", "Load and validate circuits", "ok",
           f"{width} inputs, {len(golden.primary_outputs)} outputs; golden {len(golden.gates)} "
           f"gates, faulty {len(faulty.gates)} gates", started)

    # ---- Stage 2: vectors, simulation and detection ---------------------------------
    started = time.perf_counter()
    if mode == "exhaustive":
        tested = generate_test_vectors(golden, max_vectors=1 << width)
        detection = compare_circuits(golden, faulty, tested)
    else:
        tested, detection = _sampled_detection(golden, faulty, cfg)
        notes.append(
            f"Sampled mode: {len(tested)} of 2^{width} input combinations were tested. "
            "A fault that never changes an output on those vectors would not be seen.")
    failing_count = detection.failed_count
    record("Stage 2", "Generate vectors, simulate and compare", "ok",
           f"{mode}: {len(tested)} vectors, {failing_count} failing", started)

    if failing_count == 0:
        return _no_fault_result(
            golden, faulty, cfg, mode, width, tested, detection, netlist_diff, stages, notes,
            record)

    # ---- Stage 3: trace, rank, distinguish, diagnose -------------------------------
    started = time.perf_counter()
    if mode == "exhaustive":
        evidence = tested
        diagnosis = diagnose(golden, faulty, evidence, max_vectors=1 << width, prefilter=True)
    else:
        evidence = _evidence_vectors(detection, cfg.max_evidence_vectors)
        pool = sample_vectors(golden, cfg.distinguishing_pool, seed=cfg.seed + 101)
        diagnosis = diagnose(golden, faulty, evidence, distinguishing_candidates=pool, prefilter=True)
    remaining = diagnosis.remaining_hypotheses
    gates = list(dict.fromkeys(h.gate_output for h in remaining))
    if not remaining:
        verdict = Verdict.OUT_OF_MODEL
        notes.append(
            "No single gate-type substitution explains the failures. Likely causes: several "
            "faults at once, rewired gate inputs, stuck-at faults, or a replaced gate of a "
            "different arity. This tool's fault model is one gate with its type replaced.")
    elif len(gates) == 1:
        verdict = Verdict.FAULT_LOCALISED
        if len(remaining) > 1:
            notes.append(
                f"Gate {gates[0]} is the fault location, but {len(remaining)} replacement types "
                "fit the evidence equally well.")
    else:
        verdict = Verdict.FAULT_AMBIGUOUS
        notes.append(
            f"{len(gates)} different gates explain the evidence equally well; the primary "
            "outputs cannot tell them apart (common with reconvergent or redundant logic).")
    record("Stage 3", "Trace, rank, distinguish and diagnose", "ok" if remaining else "warning",
           f"{len(diagnosis.cpt.suspect_gates)} traced gates, {len(diagnosis.rankings)} ranked "
           f"suspects, {len(diagnosis.hypotheses)} hypotheses, {len(remaining)} consistent", started)

    # ---- Stage 4: restricted repair ------------------------------------------------
    repair = final = None
    exhaustive_equivalent: bool | None = None
    holdout: tuple = ()
    if not remaining:
        stages.append(StageRecord("Stage 4", "Restricted repair", "skipped",
                                  "no consistent fault hypothesis to repair", 0.0))
        stages.append(StageRecord("Stage 5", "Independent final verification", "skipped",
                                  "nothing was repaired", 0.0))
    else:
        started = time.perf_counter()
        retried = False
        if mode == "exhaustive":
            failing_vectors = [c.vector for c in detection.failed_cases]
            training, fresh_count, _ = split_exhaustive(tested, failing_vectors, cfg.seed)
        else:
            training, fresh_count = evidence, cfg.fresh_vectors
        repair = attempt_repair(
            golden, faulty, gates, training, fresh_vector_count=fresh_count, seed=cfg.seed)
        if (mode == "exhaustive" and not repair.accepted and len(remaining) == 1
                and "ambiguous" in repair.reason):
            # Diagnosis saw every input and found one answer, but a small training
            # slice cannot separate it from look-alikes. Train on more of the space.
            training, fresh_count, _ = split_exhaustive(
                tested, failing_vectors, cfg.seed, training_share=0.75, holdout_share=0.125)
            repair = attempt_repair(
                golden, faulty, gates, training, fresh_vector_count=fresh_count, seed=cfg.seed)
            retried = True
        record("Stage 4", "Restricted repair", "ok" if repair.accepted else "warning",
               ("accepted: " if repair.accepted else "not accepted: ") + repair.reason
               + (" (retried with a larger training share)" if retried else ""), started)

        # ---- Stage 5: independent verification --------------------------------------
        started = time.perf_counter()
        if repair.accepted:
            used = {vector_index(v, signals)
                    for v in (*repair.training_vectors, *repair.verification_vectors)}
            if mode == "exhaustive":
                holdout = tuple(v for v in tested if vector_index(v, signals) not in used)
            else:
                holdout = sample_vectors(golden, cfg.holdout_vectors, seed=cfg.seed + 202, exclude=used)
            if holdout:
                final = verify_repaired_circuit(golden, repair, holdout)
            if mode == "exhaustive":
                exhaustive_equivalent = compare_circuits(
                    golden, repair.repaired_circuit, tested).failed_count == 0
            parts = []
            if final is not None:
                parts.append(f"holdout {final.passed_count}/{final.checked_count} pass")
            else:
                notes.append("No unused vectors remained for a Stage 5 holdout; "
                             "the exhaustive check below is the independent confirmation.")
            if exhaustive_equivalent is not None:
                parts.append("exhaustive equivalence " + ("proved" if exhaustive_equivalent else "FAILED"))
            ok = (final is None or final.passed) and exhaustive_equivalent is not False
            record("Stage 5", "Independent final verification", "ok" if ok else "warning",
                   "; ".join(parts) or "no verification evidence", started)
            if mode == "sampled":
                notes.append("Repair verification is sampled, not a proof of equivalence.")
        else:
            stages.append(StageRecord("Stage 5", "Independent final verification", "skipped",
                                      "Stage 4 did not accept a repair", 0.0))

    usage = VectorUsage(
        mode=mode, input_count=width, detection=len(tested),
        training=len(repair.training_vectors) if repair else 0,
        fresh=len(repair.verification_vectors) if repair else 0,
        holdout=len(holdout))
    result = PipelineResult(
        verdict=verdict, golden=golden, faulty=faulty, config=cfg, usage=usage,
        detection=detection, diagnosis=diagnosis, repair=repair, final_verification=final,
        exhaustive_equivalent=exhaustive_equivalent, localised=tuple(remaining),
        netlist_diff=netlist_diff, stages=tuple(stages), notes=tuple(notes))
    if result.matches_netlist_diff is False:
        notes.append("Cross-check FAILED: the diagnosed gate differs from the netlist diff.")
        result = _with_notes(result, notes)
    return result


def _check_interfaces(golden: Circuit, faulty: Circuit) -> None:
    if not golden.primary_inputs:
        raise PipelineInputError("The golden circuit has no primary inputs")
    try:
        compare_circuits(golden, faulty, ())
    except CircuitComparisonError as exc:
        raise PipelineInputError(
            f"{exc}. The golden and faulty circuits must declare the same INPUT and OUTPUT names."
        ) from exc


def _sampled_detection(golden: Circuit, faulty: Circuit, cfg: PipelineConfig):
    """Test sampled vectors; escalate the budget while no mismatch has shown up."""
    signals = tuple(golden.primary_inputs)
    tested = list(initial_detection_vectors(golden, cfg.detection_vectors, cfg.seed))
    comparison = compare_circuits(golden, faulty, tested)
    batch, round_number = cfg.detection_vectors, 0
    while comparison.failed_count == 0 and len(tested) < cfg.max_detection_vectors:
        round_number += 1
        batch *= 4
        seen = {vector_index(v, signals) for v in tested}
        extra = sample_vectors(
            golden, min(batch, cfg.max_detection_vectors - len(tested)),
            seed=cfg.seed + round_number, exclude=seen)
        if not extra:
            break
        extra_comparison = compare_circuits(golden, faulty, extra)
        tested.extend(extra)
        comparison = CircuitComparisonResult(comparison.cases + extra_comparison.cases)
    return tuple(tested), comparison


def _evidence_vectors(detection: CircuitComparisonResult, limit: int):
    """A bounded, balanced mix of failing and passing vectors for diagnosis and repair."""
    failing = [case.vector for case in detection.failed_cases][: max(1, limit // 2)]
    passing = [case.vector for case in detection.passed_cases][: max(0, limit - len(failing))]
    return tuple(failing + passing)


def _no_fault_result(golden, faulty, cfg, mode, width, tested, detection, netlist_diff,
                     stages, notes, record):
    started = time.perf_counter()
    equivalent = True if mode == "exhaustive" else None
    if mode == "exhaustive":
        notes.append(f"All {len(tested)} input combinations match: the circuits are functionally equivalent.")
    else:
        notes.append(f"No mismatch in {len(tested)} vectors. This does not prove the circuits are equivalent.")
    for stage, name in (("Stage 3", "Trace, rank, distinguish and diagnose"),
                        ("Stage 4", "Restricted repair"),
                        ("Stage 5", "Independent final verification")):
        stages.append(StageRecord(stage, name, "skipped", "no failing vectors", 0.0))
    usage = VectorUsage(mode, width, len(tested), 0, 0, 0)
    return PipelineResult(
        verdict=Verdict.NO_FAULT_DETECTED, golden=golden, faulty=faulty, config=cfg, usage=usage,
        detection=detection, diagnosis=None, repair=None, final_verification=None,
        exhaustive_equivalent=equivalent, localised=(), netlist_diff=netlist_diff,
        stages=tuple(stages), notes=tuple(notes))


def _with_notes(result: PipelineResult, notes: list[str]) -> PipelineResult:
    return PipelineResult(
        result.verdict, result.golden, result.faulty, result.config, result.usage,
        result.detection, result.diagnosis, result.repair, result.final_verification,
        result.exhaustive_equivalent, result.localised, result.netlist_diff,
        result.stages, tuple(notes))
