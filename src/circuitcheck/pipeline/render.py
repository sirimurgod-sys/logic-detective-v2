"""Human-readable and machine-readable views of a PipelineResult."""

from circuitcheck.diagnosis import diagnosis_report_data, render_diagnosis_report
from circuitcheck.faults import structural_differences
from circuitcheck.verification import render_final_verification_report

from .result import PipelineResult, Verdict

_HEADLINES = {
    Verdict.NO_FAULT_DETECTED: "NO FAULT DETECTED",
    Verdict.FAULT_LOCALISED: "FAULT LOCALISED",
    Verdict.FAULT_AMBIGUOUS: "FAULT AMBIGUOUS - several gates fit the evidence",
    Verdict.OUT_OF_MODEL: "FAULT NOT EXPLAINED - outside the single-gate-substitution model",
}


def headline(result: PipelineResult) -> str:
    """One-line verdict. A sampled "no fault" is never presented as a proof."""
    if result.verdict is Verdict.NO_FAULT_DETECTED and result.usage.mode == "sampled":
        return (f"NO FAULT FOUND in {result.usage.detection} sampled vectors - "
                "equivalence NOT proven (a rarely-triggered fault could still exist)")
    return _HEADLINES[result.verdict]


def repair_changes(result: PipelineResult) -> tuple[str, ...]:
    """How the accepted repair differs from the faulty netlist, e.g. ``G7: NOR -> NAND``."""
    if not result.repaired:
        return ()
    return structural_differences(result.faulty, result.repair.repaired_circuit)


def _fault_lines(result: PipelineResult) -> list[str]:
    lines = []
    for hypothesis in result.localised:
        lines.append(
            f"gate {hypothesis.gate_output}: golden {hypothesis.original_type.value}, "
            f"behaves like {hypothesis.replacement_type.value}")
    return lines


def render_summary(result: PipelineResult, *, golden_name: str = "golden",
                   faulty_name: str = "faulty") -> str:
    """Compact terminal report."""
    usage = result.usage
    lines = [
        "THE LOGIC DETECTIVE",
        f"  golden: {golden_name} ({len(result.golden.gates)} gates)   "
        f"faulty: {faulty_name} ({len(result.faulty.gates)} gates)",
        f"  mode: {usage.mode}, {usage.input_count} inputs, "
        f"{usage.detection} vectors tested, {result.detection.failed_count} failing",
        "",
        f"VERDICT: {headline(result)}",
    ]
    if result.confidence:
        lines.append(f"  location certainty: {result.confidence.upper()} ({result.confidence_basis})")
    if result.verdict in (Verdict.FAULT_LOCALISED, Verdict.FAULT_AMBIGUOUS):
        label = "faulty gate" if result.verdict is Verdict.FAULT_LOCALISED else "candidates"
        for line in _fault_lines(result):
            lines.append(f"  {label}: {line}")
    if result.repair is not None:
        if result.repaired:
            lines.append(f"  repair: replace {'; '.join(repair_changes(result))} (in the faulty netlist)")
        else:
            lines.append(f"  repair: not applied - {result.repair.reason}")
        if result.repaired:
            checks = []
            if result.final_verification is not None:
                fv = result.final_verification
                checks.append(f"holdout {fv.passed_count}/{fv.checked_count}")
            if result.exhaustive_equivalent is not None:
                checks.append("exhaustive equivalence "
                              + ("PROVED" if result.exhaustive_equivalent else "FAILED"))
            lines.append("  verification: " + ", ".join(checks)
                         + ("  -> VERIFIED" if result.repair_verified else "  -> NOT VERIFIED"))
    if result.matches_netlist_diff is not None:
        lines.append("  cross-check vs netlist diff: "
                     + ("agrees" if result.matches_netlist_diff else "DISAGREES"))
    lines += ["", "PIPELINE"]
    for stage in result.stages:
        lines.append(f"  [{stage.status:^7}] {stage.stage}: {stage.name} "
                     f"({stage.seconds:.2f}s) - {stage.detail}")
    if result.notes:
        lines += ["", "NOTES"]
        lines += [f"  - {note}" for note in result.notes]
    return "\n".join(lines) + "\n"


EVIDENCE_LINE_LIMIT = 24


def _demote(markdown: str, levels: int, *, limit: int = EVIDENCE_LINE_LIMIT) -> str:
    """Shift headings down and cap each section's length.

    A 512-vector run would otherwise produce a multi-megabyte report; the full
    evidence stays available through the Python API.
    """
    out: list[str] = []
    section: list[str] = []

    def flush() -> None:
        if len(section) > limit:
            out.extend(section[:limit])
            out.append(f"- ... {len(section) - limit} more line(s) omitted")
        else:
            out.extend(section)
        section.clear()

    for line in markdown.splitlines():
        if line.startswith("#"):
            flush()
            out.append("#" * levels + line)
        else:
            section.append(line)
    flush()
    return "\n".join(out)


def render_markdown(result: PipelineResult, *, golden_name: str = "golden",
                    faulty_name: str = "faulty") -> str:
    """Full Markdown report including the stage reports."""
    usage = result.usage
    lines = [
        "# The Logic Detective - Run Report", "",
        f"**Verdict:** {headline(result)}  ",
        f"**Golden:** `{golden_name}` | **Faulty:** `{faulty_name}`  ",
        f"**Mode:** {usage.mode} ({usage.input_count} inputs) | **Seed:** {result.config.seed}", "",
    ]
    if result.localised:
        lines += ["## Fault location", ""]
        lines += [f"- {line}" for line in _fault_lines(result)]
        if result.confidence:
            lines += ["", f"Location certainty: **{result.confidence.upper()}** ({result.confidence_basis})"]
        lines.append("")
    if result.repair is not None:
        lines += ["## Repair", ""]
        if result.repaired:
            lines.append(f"- Replace {'; '.join(repair_changes(result))} in the faulty netlist.")
            lines.append(f"- Independently verified: **{'yes' if result.repair_verified else 'no'}**")
        else:
            lines.append(f"- Not applied: {result.repair.reason}")
        lines.append("")
    lines += ["## Vectors used", "",
              "| Purpose | Vectors |", "|---|---:|",
              f"| Detection (Stage 2) | {usage.detection} |",
              f"| Repair training (Stage 4) | {usage.training} |",
              f"| Repair fresh re-verification (Stage 4) | {usage.fresh} |",
              f"| Independent holdout (Stage 5) | {usage.holdout} |", "",
              "## Pipeline stages", "",
              "| Stage | Step | Status | Time (s) | Detail |", "|---|---|---|---:|---|"]
    for stage in result.stages:
        lines.append(f"| {stage.stage} | {stage.name} | {stage.status} | {stage.seconds:.2f} | {stage.detail} |")
    if result.notes:
        lines += ["", "## Notes", ""] + [f"- {note}" for note in result.notes]
    if result.diagnosis is not None:
        lines += ["", "## Stage 3 diagnosis detail", "",
                  _demote(render_diagnosis_report(result.diagnosis, result.repair), 2)]
    if result.final_verification is not None:
        lines += ["", "## Stage 5 final verification detail", "",
                  _demote(render_final_verification_report(result.final_verification), 2)]
    return "\n".join(lines).rstrip() + "\n"


def result_to_dict(result: PipelineResult, *, golden_name: str = "golden",
                   faulty_name: str = "faulty") -> dict:
    """JSON-serialisable summary of a run."""
    fv = result.final_verification
    return {
        "verdict": result.verdict.value,
        "golden": golden_name,
        "faulty": faulty_name,
        "mode": result.usage.mode,
        "confidence": result.confidence,
        "confidence_basis": result.confidence_basis,
        "fault_gates": list(result.fault_gates),
        "fault_hypotheses": [h.label for h in result.localised],
        "repair": None if result.repair is None else {
            "accepted": result.repaired,
            "verified": result.repair_verified,
            "changes": list(repair_changes(result)),
            "reason": result.repair.reason,
        },
        "final_verification": None if fv is None else {
            "passed": fv.passed, "checked": fv.checked_count, "failed": fv.failed_count},
        "exhaustive_equivalent": result.exhaustive_equivalent,
        "vectors": {
            "inputs": result.usage.input_count, "detection": result.usage.detection,
            "failing": result.detection.failed_count, "training": result.usage.training,
            "fresh": result.usage.fresh, "holdout": result.usage.holdout},
        "netlist_diff": list(result.netlist_diff),
        "matches_netlist_diff": result.matches_netlist_diff,
        "stages": [{"stage": s.stage, "name": s.name, "status": s.status,
                    "detail": s.detail, "seconds": round(s.seconds, 4)} for s in result.stages],
        "notes": list(result.notes),
        "diagnosis": None if result.diagnosis is None
        else _trim_diagnosis(diagnosis_report_data(result.diagnosis, result.repair)),
    }


def _trim_diagnosis(data: dict, *, keep: int = 10) -> dict:
    """Keep the JSON small: counts plus the first few examples of bulky evidence."""
    trimmed = dict(data)
    total = len(data["mismatches"])
    trimmed["mismatches"] = data["mismatches"][:keep]
    trimmed["mismatches_total"] = total
    trimmed["suspect_evidence"] = [
        {**item, "supporting_failures": item["supporting_failures"][:3],
         "supporting_failures_total": len(item["supporting_failures"])}
        for item in data["suspect_evidence"]
    ]
    trimmed["hypotheses"] = [h for h in data["hypotheses"] if h["consistent"]]
    trimmed["hypotheses_total"] = len(data["hypotheses"])
    return trimmed
