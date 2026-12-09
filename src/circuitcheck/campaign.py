"""Fault-injection campaigns: measure how well the Logic Detective finds known faults.

For every injected single-gate substitution the true answer is known, so each run
can be scored. A fault is an *exact* hit when the one remaining hypothesis is the
injected one. The injected fault is always consistent with its own evidence, so
the ``wrong`` and ``out_of_model`` categories should stay at zero; a non-zero count
means a bug.
"""

import random
import time
from collections import Counter
from dataclasses import dataclass

from circuitcheck.core import Circuit
from circuitcheck.diagnosis import FaultHypothesis
from circuitcheck.faults import enumerate_single_faults, functionally_equivalent
from circuitcheck.pipeline import PipelineConfig, Verdict, run_pipeline

CATEGORIES = (
    "exact", "gate_only", "ambiguous", "wrong", "out_of_model",
    "missed", "undetected", "equivalent",
)


@dataclass(frozen=True, slots=True)
class FaultOutcome:
    circuit: str
    fault: str
    category: str
    candidates: int
    gates: int
    repaired: bool
    verified: bool
    seconds: float


def classify(truth: FaultHypothesis, result, *, equivalent: bool | None) -> str:
    """Score one pipeline result against the injected fault ``truth``."""
    if result.verdict is Verdict.NO_FAULT_DETECTED:
        if equivalent:
            return "equivalent"
        return "missed" if equivalent is False else "undetected"
    if result.verdict is Verdict.OUT_OF_MODEL:
        return "out_of_model"
    key = (truth.gate_output, truth.replacement_type)
    remaining = {(h.gate_output, h.replacement_type) for h in result.localised}
    if key not in remaining:
        return "wrong"
    if len(remaining) == 1:
        return "exact"
    gates = {h.gate_output for h in result.localised}
    return "gate_only" if len(gates) == 1 else "ambiguous"


def run_campaign(
    golden: Circuit, name: str, *, max_faults: int | None = 40, seed: int = 2026,
    config: PipelineConfig | None = None, equivalence_max_inputs: int = 14,
) -> list[FaultOutcome]:
    """Inject faults one at a time and score the detective on each."""
    cfg = config or PipelineConfig(seed=seed)
    faults = list(enumerate_single_faults(golden))
    random.Random(seed).shuffle(faults)
    if max_faults is not None:
        faults = faults[:max_faults]
    can_prove_equivalence = len(golden.primary_inputs) <= equivalence_max_inputs
    outcomes = []
    for fault in faults:
        faulty = fault.apply(golden)
        equivalent = None
        if can_prove_equivalence:
            equivalent = functionally_equivalent(golden, faulty, max_inputs=equivalence_max_inputs)
        started = time.perf_counter()
        if equivalent:
            # Nothing to find. Still run the tool: it must say "no fault".
            result = run_pipeline(golden, faulty, cfg)
        else:
            result = run_pipeline(golden, faulty, cfg)
        outcomes.append(FaultOutcome(
            circuit=name, fault=fault.label,
            category=classify(fault, result, equivalent=equivalent),
            candidates=len(result.localised), gates=len(result.fault_gates),
            repaired=result.repaired, verified=result.repair_verified,
            seconds=time.perf_counter() - started))
    return outcomes


def summarise(outcomes: list[FaultOutcome]) -> dict:
    """Aggregate one circuit's outcomes into the numbers worth reporting."""
    counts = Counter(o.category for o in outcomes)
    total = len(outcomes)
    findable = total - counts["equivalent"] - counts["undetected"]
    detected = sum(counts[c] for c in ("exact", "gate_only", "ambiguous", "wrong", "out_of_model"))
    located = counts["exact"] + counts["gate_only"] + counts["ambiguous"]
    repaired = sum(o.repaired for o in outcomes)
    verified = sum(o.verified for o in outcomes)
    return {
        "circuit": outcomes[0].circuit if outcomes else "",
        "faults": total,
        "counts": {c: counts[c] for c in CATEGORIES},
        "detectable": findable,
        "detected": detected,
        "located_truth_in_candidates": located,
        "exact_rate": (counts["exact"] / detected) if detected else None,
        "gate_rate": ((counts["exact"] + counts["gate_only"]) / detected) if detected else None,
        "repaired": repaired,
        "verified": verified,
        "mean_seconds": (sum(o.seconds for o in outcomes) / total) if total else 0.0,
    }


def render_campaign_table(summaries: list[dict]) -> str:
    """Markdown table: one row per circuit."""
    header = ("| Circuit | Faults | Equivalent | Missed/undetected | Detected | Exact | Right gate | "
              "Ambiguous | Wrong | Repaired+verified | Avg s |")
    rule = "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    rows = [header, rule]
    for s in summaries:
        c = s["counts"]
        rows.append(
            f"| {s['circuit']} | {s['faults']} | {c['equivalent']} | {c['missed'] + c['undetected']} | "
            f"{s['detected']} | {c['exact']} | {c['gate_only']} | {c['ambiguous']} | "
            f"{c['wrong'] + c['out_of_model']} | {s['verified']} | {s['mean_seconds']:.2f} |")
    return "\n".join(rows) + "\n"
