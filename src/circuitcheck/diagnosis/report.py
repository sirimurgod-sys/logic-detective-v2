"""Transparent Markdown and dictionary diagnosis reporting."""
from .engine import DiagnosisResult


def diagnosis_report_data(result: DiagnosisResult, repair_result=None) -> dict:
    remaining_count = len(result.remaining_hypotheses)
    if (remaining_count == 1 and len(result.hypotheses) > 1
            and result.distinguishing.vectors and not result.distinguishing.unresolved_pairs):
        confidence, confidence_basis = "High", "One hypothesis remains after observed and distinguishing-vector checks; confidence is limited to the enumerated single-gate substitution model."
    elif remaining_count in (1, 2) and result.comparison.failed_count:
        confidence, confidence_basis = "Medium", "A small candidate set remains, but alternatives or model limitations prevent a stronger conclusion."
    else:
        confidence, confidence_basis = "Low", "Evidence is insufficient to isolate a small, distinguishable candidate set."
    return {
        "status": ("no_consistent_hypothesis" if remaining_count == 0 else
                   "single_hypothesis_remains" if remaining_count == 1 else
                   "multiple_hypotheses_remain"),
        "confidence": confidence,
        "confidence_basis": confidence_basis,
        "passing_test_cases": result.comparison.passed_count,
        "failing_test_cases": result.comparison.failed_count,
        "mismatches": [
            {"vector": {s.name: v for s, v in case.vector.assignments},
             "expected": {s.name: v for s, v in case.expected_outputs.items()},
             "actual": {s.name: v for s, v in case.actual_outputs.items()},
             "mismatching_outputs": [s.name for s in case.mismatching_outputs]}
            for case in result.comparison.failed_cases
        ],
        "suspects": [
            {"gate_output": item.gate.output.name, "gate_type": item.gate.gate_type.value,
             "rank": item.rank, "cc0": item.controllability_0,
             "cc1": item.controllability_1, "observability": item.observability,
             "heuristic_score": item.score}
            for item in result.rankings
        ],
        "cpt_intersection": [g.output.name for g in result.cpt.intersection_gates],
        "suspect_evidence": [
            {"gate_output": gate.output.name, "gate_type": gate.gate_type.value,
             "supporting_failures": [
                 {"vector": {s.name: v for s, v in trace.vector.assignments},
                  "mismatching_outputs": [signal.name for signal in trace.mismatching_outputs]}
                 for trace in result.cpt.traces if gate in trace.gates
             ]}
            for gate in result.cpt.suspect_gates
        ],
        "distinguishing_vectors": [
            {"vector": {s.name: v for s, v in item.vector.assignments},
             "distinguishes": [list(pair) for pair in item.distinguishes]}
            for item in result.distinguishing.vectors
        ],
        "unresolved_hypothesis_pairs": [list(pair) for pair in result.distinguishing.unresolved_pairs],
        "hypotheses": [
            {"hypothesis": a.hypothesis.label, "consistent": a.consistent_with_observations,
             "supporting_vectors": a.supporting_vectors,
             "contradicted_vectors": a.contradicted_vectors}
            for a in result.assessments
        ],
        "remaining_hypotheses": [h.label for h in result.remaining_hypotheses],
        "repair": None if repair_result is None else {
            "accepted": repair_result.accepted,
            "reason": repair_result.reason,
            "suspect_signals": [signal.name for signal in repair_result.suspect_signals],
            "baseline_failing_cases": (
                None if repair_result.baseline_comparison is None
                else repair_result.baseline_comparison.failed_count
            ),
            "fresh_verification_cases": len(repair_result.verification_vectors),
            "fresh_verification_failures": (
                None if repair_result.verification_comparison is None
                else repair_result.verification_comparison.failed_count
            ),
            "candidate_results": [
                {"hypothesis": item.hypothesis.label,
                 "passed_training": item.passed_training,
                 "passed_fresh_verification": item.passed_fresh_verification,
                 "fresh_passed_count": item.fresh_passed_count,
                 "fresh_failed_count": item.fresh_failed_count}
                for item in repair_result.candidates
            ],
        },
        "confidence_note": "Evidence-based candidate status, not a calibrated probability. A single remaining hypothesis is not formal proof.",
    }


def render_diagnosis_report(result: DiagnosisResult, repair_result=None) -> str:
    data = diagnosis_report_data(result, repair_result)
    lines = ["# The Logic Detective – Diagnosis Report", "",
             f"**Status:** {data['status']}",
             f"**Evidence confidence:** {data['confidence']} – {data['confidence_basis']}",
             f"**Passing cases:** {data['passing_test_cases']}",
             f"**Failing cases:** {data['failing_test_cases']}", "",
             "## Suspect ranking", "",
             "| Rank | Gate output | Type | CC0 | CC1 | CO | Score |",
             "|---:|---|---|---:|---:|---:|---:|"]
    for item in data["suspects"]:
        lines.append(f"| {item['rank']} | {item['gate_output']} | {item['gate_type']} | {item['cc0']} | {item['cc1']} | {item['observability']} | {item['heuristic_score']} |")
    lines += ["", "## Why gates were suspected", ""]
    for evidence in data["suspect_evidence"]:
        lines.append(f"- **{evidence['gate_output']} ({evidence['gate_type']})** appears in {len(evidence['supporting_failures'])} failing trace(s)")
        for failure in evidence["supporting_failures"]:
            lines.append(f"  - Vector `{failure['vector']}`; mismatching outputs: {', '.join(failure['mismatching_outputs'])}")
    lines += ["", "## Remaining fault hypotheses", ""]
    lines += [f"- {h}" for h in data["remaining_hypotheses"]] or ["- None established"]
    lines += ["", "## Mismatch evidence", ""]
    for item in data["mismatches"]:
        lines.append(f"- Input `{item['vector']}`: expected `{item['expected']}`, actual `{item['actual']}`; mismatches: {', '.join(item['mismatching_outputs'])}")
    lines += ["", "## Distinguishing vectors", ""]
    lines += [f"- `{v['vector']}` separates {v['distinguishes']}" for v in data["distinguishing_vectors"]] or ["- No separating vector was found or fewer than two hypotheses were available."]
    if data["repair"] is not None:
        lines += ["", "## Repair and fresh-vector re-verification", "",
                  f"- Accepted: {data['repair']['accepted']}",
                  f"- Result: {data['repair']['reason']}",
                  f"- Ranked suspects considered: {', '.join(data['repair']['suspect_signals']) or 'None'}",
                  f"- Baseline failing cases: {data['repair']['baseline_failing_cases']}",
                  f"- Fresh verification cases: {data['repair']['fresh_verification_cases']}",
                  f"- Fresh verification failures: {data['repair']['fresh_verification_failures']}"]
        for candidate in data["repair"]["candidate_results"]:
            lines.append(f"- {candidate['hypothesis']}: fresh verification passed={candidate['passed_fresh_verification']} ({candidate['fresh_passed_count']} passed, {candidate['fresh_failed_count']} failed)")
    lines += ["", f"> {data['confidence_note']}"]
    return "\n".join(lines) + "\n"
