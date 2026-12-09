"""Self-contained HTML report with a levelised circuit diagram.

Red marks the diagnosed gate, amber the gates that every failing trace passes
through (the structural suspects), and grey the rest. No external assets.
"""

from collections import defaultdict
from html import escape

from circuitcheck.core import Circuit, Signal

from .render import headline, repair_changes
from .result import PipelineResult, Verdict

NODE_W, NODE_H = 64, 32
COL_W, ROW_H = 120, 48
MARGIN = 24

_CSS = """
:root{--bg:#fff;--fg:#1c2330;--muted:#5d6878;--line:#c5ccd8;--card:#f5f7fa;--gate:#e9eef6;
--fault:#d6342c;--faultbg:#fde6e4;--suspect:#d99a1e;--suspectbg:#fdf1d6;--ok:#1f8a4c;--okbg:#def4e6;
--info:#2a62c4;--infobg:#e1ebfb}
@media (prefers-color-scheme:dark){:root{--bg:#12161d;--fg:#e6eaf1;--muted:#99a3b3;--line:#3a4352;
--card:#1b212b;--gate:#242c39;--fault:#ff6b61;--faultbg:#4a2220;--suspect:#e8b64a;--suspectbg:#43361a;
--ok:#4cc77f;--okbg:#17382a;--info:#7aa7f0;--infobg:#1b2c4a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:1100px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px}
.sub{color:var(--muted);margin:0 0 16px}
.banner{border-radius:10px;padding:14px 16px;margin:12px 0;font-weight:600;font-size:17px}
.banner small{display:block;font-weight:400;font-size:14px;margin-top:4px}
.v-localised{background:var(--okbg);color:var(--ok)}.v-nofault{background:var(--infobg);color:var(--info)}
.v-ambiguous{background:var(--suspectbg);color:var(--suspect)}.v-model{background:var(--faultbg);color:var(--fault)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px}
.card{background:var(--card);border-radius:8px;padding:10px 12px}
.card b{display:block;font-size:12px;color:var(--muted);font-weight:500;text-transform:uppercase;letter-spacing:.04em}
.card span{font-size:16px;font-weight:600}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500}td.num{text-align:right;font-variant-numeric:tabular-nums}
code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px}
.diagram{overflow:auto;border:1px solid var(--line);border-radius:8px;background:var(--card);padding:6px}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--muted);margin:8px 0}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}
svg text{font-family:ui-monospace,Menlo,Consolas,monospace;fill:var(--fg)}
.wire{fill:none;stroke:var(--line);stroke-width:1.3}.wire.hot{stroke:var(--suspect);stroke-width:1.6}
.wire.bad{stroke:var(--fault);stroke-width:2}
.gate rect{fill:var(--gate);stroke:var(--line);stroke-width:1.2;rx:5}
.gate.suspect rect{fill:var(--suspectbg);stroke:var(--suspect);stroke-width:1.6}
.gate.fault rect{fill:var(--faultbg);stroke:var(--fault);stroke-width:2.4}
.pin rect{fill:none;stroke:var(--line);stroke-width:1;rx:9}
.small{font-size:10.5px;fill:var(--muted)}.type{font-size:12px;font-weight:700}
.outtag{font-size:11px;fill:var(--info);font-weight:700}
details{margin:8px 0}summary{cursor:pointer;color:var(--info)}
.status-ok{color:var(--ok)}.status-warning{color:var(--suspect)}.status-skipped{color:var(--muted)}
"""

_VERDICT_CLASS = {
    Verdict.NO_FAULT_DETECTED: "v-nofault",
    Verdict.FAULT_LOCALISED: "v-localised",
    Verdict.FAULT_AMBIGUOUS: "v-ambiguous",
    Verdict.OUT_OF_MODEL: "v-model",
}


def _levels(circuit: Circuit) -> dict[Signal, int]:
    level = {signal: 0 for signal in circuit.primary_inputs}
    for gate in circuit.topological_order:
        level[gate.output] = 1 + max(level[s] for s in gate.inputs)
    return level


def _arrange(circuit: Circuit) -> dict[Signal, tuple[float, float]]:
    """Column per logic level; rows ordered by the average row of their drivers."""
    level = _levels(circuit)
    columns: dict[int, list[Signal]] = defaultdict(list)
    for signal in circuit.primary_inputs:
        columns[0].append(signal)
    for gate in circuit.topological_order:
        columns[level[gate.output]].append(gate.output)
    row: dict[Signal, float] = {s: float(i) for i, s in enumerate(columns[0])}
    for depth in sorted(columns):
        if depth == 0:
            continue
        def key(signal, row=row):
            gate = circuit.get_driver(signal)
            return sum(row[s] for s in gate.inputs) / len(gate.inputs)
        ordered = sorted(columns[depth], key=key)
        columns[depth] = ordered
        for index, signal in enumerate(ordered):
            row[signal] = float(index)
    tallest = max(len(v) for v in columns.values())
    positions = {}
    for depth, signals in columns.items():
        offset = (tallest - len(signals)) / 2
        for index, signal in enumerate(signals):
            positions[signal] = (
                MARGIN + depth * COL_W, MARGIN + (index + offset) * ROW_H)
    return positions


def circuit_svg(result: PipelineResult) -> str:
    """Inline SVG of the golden circuit with suspects highlighted."""
    circuit = result.golden
    positions = _arrange(circuit)
    fault_nets = set(result.fault_gates)
    suspect_nets: set[str] = set()
    if result.diagnosis is not None:
        cpt = result.diagnosis.cpt
        suspect_nets = {g.output.name for g in (cpt.intersection_gates or cpt.suspect_gates)}
    outputs = {s.name for s in circuit.primary_outputs}
    width = max(x for x, _ in positions.values()) + NODE_W + 110
    height = max(y for _, y in positions.values()) + NODE_H + MARGIN
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
             f'viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="Circuit diagram">']
    wires, nodes = [], []
    for gate in circuit.topological_order:
        gx, gy = positions[gate.output]
        count = len(gate.inputs)
        for k, source in enumerate(gate.inputs):
            sx, sy = positions[source]
            x1, y1 = sx + NODE_W, sy + NODE_H / 2
            x2, y2 = gx, gy + NODE_H * (k + 1) / (count + 1)
            bend = max(24.0, (x2 - x1) / 2)
            cls = "wire"
            if gate.output.name in fault_nets:
                cls += " bad"
            elif gate.output.name in suspect_nets and source.name in suspect_nets:
                cls += " hot"
            wires.append(f'<path class="{cls}" d="M{x1:.1f} {y1:.1f} C{x1 + bend:.1f} {y1:.1f} '
                         f'{x2 - bend:.1f} {y2:.1f} {x2:.1f} {y2:.1f}"/>')
    for signal in circuit.primary_inputs:
        x, y = positions[signal]
        nodes.append(f'<g class="pin"><rect x="{x:.1f}" y="{y + 4:.1f}" width="{NODE_W}" height="{NODE_H - 8}"/>'
                     f'<text x="{x + NODE_W / 2:.1f}" y="{y + NODE_H / 2 + 4:.1f}" text-anchor="middle" '
                     f'class="small">{escape(signal.name)}</text></g>')
    for gate in circuit.topological_order:
        x, y = positions[gate.output]
        name = gate.output.name
        cls = "gate fault" if name in fault_nets else "gate suspect" if name in suspect_nets else "gate"
        tip = f"{name} = {gate.gate_type.value}({', '.join(s.name for s in gate.inputs)})"
        label = gate.gate_type.value
        if name in fault_nets:
            behaves = sorted({h.replacement_type.value for h in result.localised if h.gate_output.name == name})
            tip += f" - diagnosed fault: behaves like {', '.join(behaves)}"
        nodes.append(
            f'<g class="{cls}"><title>{escape(tip)}</title>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{NODE_W}" height="{NODE_H}"/>'
            f'<text x="{x + NODE_W / 2:.1f}" y="{y + 14:.1f}" text-anchor="middle" class="type">{escape(label)}</text>'
            f'<text x="{x + NODE_W / 2:.1f}" y="{y + 26:.1f}" text-anchor="middle" class="small">{escape(name)}</text>'
            + (f'<text x="{x + NODE_W + 6:.1f}" y="{y + NODE_H / 2 + 4:.1f}" class="outtag">&#9654; OUT</text>'
               if name in outputs else "")
            + "</g>")
    parts.extend(wires)
    parts.extend(nodes)
    parts.append("</svg>")
    return "".join(parts)


def _table(headers: list[str], rows: list[list[str]], numeric: set[int] = frozenset()) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(
            f'<td class="num">{cell}</td>' if i in numeric else f"<td>{cell}</td>"
            for i, cell in enumerate(row)) + "</tr>" for row in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def render_html(result: PipelineResult, *, golden_name: str = "golden", faulty_name: str = "faulty") -> str:
    usage = result.usage
    banner_detail = ""
    if result.fault_gates:
        banner_detail = (f"Faulty gate: {', '.join(escape(g) for g in result.fault_gates)}"
                         if result.verdict is Verdict.FAULT_LOCALISED
                         else f"Candidate gates: {', '.join(escape(g) for g in result.fault_gates)}")
        if result.confidence:
            banner_detail += f" &middot; location certainty {escape(result.confidence)}"
    cards = [("Mode", f"{usage.mode} ({usage.input_count} inputs)"),
             ("Vectors tested", f"{usage.detection} ({result.detection.failed_count} failing)")]
    if result.repair is not None:
        if result.repaired:
            cards.append(("Repair", escape("; ".join(repair_changes(result)))))
            cards.append(("Independently verified", "yes" if result.repair_verified else "no"))
        else:
            cards.append(("Repair", "not applied"))
    if result.matches_netlist_diff is not None:
        cards.append(("Netlist-diff cross-check", "agrees" if result.matches_netlist_diff else "DISAGREES"))
    card_html = "".join(f'<div class="card"><b>{escape(k)}</b><span>{v}</span></div>' for k, v in cards)

    hypothesis_rows = []
    if result.diagnosis is not None:
        remaining = {h.label for h in result.localised}
        for assessment in result.diagnosis.assessments:
            if assessment.consistent_with_observations:
                label = assessment.hypothesis.label
                hypothesis_rows.append([escape(label), "consistent",
                                        str(assessment.supporting_vectors)])
        ranking_rows = [[str(r.rank), escape(r.gate.output.name), escape(r.gate.gate_type.value),
                         f"{r.score}"] for r in result.diagnosis.rankings[:12]]
    else:
        ranking_rows = []

    stage_rows = [[escape(s.stage), escape(s.name),
                   f'<span class="status-{escape(s.status)}">{escape(s.status)}</span>',
                   f"{s.seconds:.2f}", escape(s.detail)] for s in result.stages]
    mismatch_rows = []
    for case in result.detection.failed_cases[:8]:
        vec = " ".join(f"{s.name}={int(v)}" for s, v in case.vector.assignments)
        exp = " ".join(f"{s.name}={int(v)}" for s, v in case.expected_outputs.items())
        act = " ".join(f"{s.name}={int(v)}" for s, v in case.actual_outputs.items())
        mismatch_rows.append([f"<code>{escape(vec)}</code>", f"<code>{escape(exp)}</code>",
                              f"<code>{escape(act)}</code>",
                              escape(", ".join(s.name for s in case.mismatching_outputs))])

    sections = [
        f"<h1>The Logic Detective</h1>"
        f'<p class="sub">golden <code>{escape(golden_name)}</code> &middot; faulty <code>{escape(faulty_name)}</code></p>',
        f'<div class="banner {_VERDICT_CLASS[result.verdict]}">{escape(headline(result))}'
        f"<small>{banner_detail}</small></div>",
        f'<div class="grid">{card_html}</div>',
        "<h2>Circuit</h2>",
        '<div class="legend"><span><i style="background:var(--fault)"></i>diagnosed fault</span>'
        '<span><i style="background:var(--suspect)"></i>traced suspect (on every failing path)</span>'
        '<span><i style="background:var(--line)"></i>cleared</span></div>',
        f'<div class="diagram">{circuit_svg(result)}</div>',
    ]
    if hypothesis_rows:
        sections += ["<h2>Fault hypotheses consistent with the evidence</h2>",
                     _table(["Hypothesis", "Status", "Vectors supporting"], hypothesis_rows, {2})]
    if ranking_rows:
        sections += ["<details><summary>Suspect ranking (Stage 3 heuristic)</summary>",
                     _table(["Rank", "Gate", "Type", "Score"], ranking_rows, {0, 3}), "</details>"]
    if mismatch_rows:
        sections += ["<details><summary>Example failing vectors</summary>",
                     _table(["Input", "Expected", "Actual", "Mismatching outputs"], mismatch_rows),
                     "</details>"]
    sections += ["<h2>Pipeline</h2>",
                 _table(["Stage", "Step", "Status", "Seconds", "Detail"], stage_rows, {3})]
    if result.notes:
        sections += ["<h2>Notes</h2><ul>" + "".join(f"<li>{escape(n)}</li>" for n in result.notes) + "</ul>"]
    body = "\n".join(sections)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Logic Detective report</title><style>{_CSS}</style></head>"
            f"<body><main>{body}</main></body></html>\n")
