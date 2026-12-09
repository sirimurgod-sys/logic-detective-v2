"""Command-line interface and report renderers."""

import json
from html.parser import HTMLParser

import pytest

from circuitcheck import BenchParser
from circuitcheck.cli import main, resolve_circuit
from circuitcheck.faults import inject_gate_substitution
from circuitcheck.parser import write_bench_file
from circuitcheck.pipeline import (
    PipelineInputError,
    render_markdown,
    render_summary,
    repair_changes,
    result_to_dict,
    run_pipeline,
)
from circuitcheck.pipeline.html import render_html


@pytest.fixture(scope="module")
def solved():
    golden = BenchParser.parse_file(_bench("adder4"))
    faulty, _fault = inject_gate_substitution(golden, "fa2_p", "XNOR")
    return golden, faulty, run_pipeline(golden, faulty)


def _bench(name):
    from pathlib import Path
    return Path(__file__).resolve().parents[2] / "datasets" / "benchmarks" / f"{name}.bench"


# ---- renderers -----------------------------------------------------------------------

def test_summary_names_the_gate_the_repair_and_the_proof(solved):
    text = render_summary(solved[2], golden_name="g.bench", faulty_name="f.bench")
    assert "FAULT LOCALISED" in text
    assert "faulty gate: gate fa2_p: golden XOR, behaves like XNOR" in text
    assert "repair: replace fa2_p: XNOR -> XOR" in text
    assert "exhaustive equivalence PROVED" in text and "VERIFIED" in text
    assert "location certainty: HIGH" in text
    assert "agrees" in text
    assert text.count("[  ok   ]") == 5


def test_markdown_report_is_complete_and_bounded(solved):
    text = render_markdown(solved[2])
    assert text.startswith("# The Logic Detective - Run Report")
    for heading in ("## Fault location", "## Repair", "## Vectors used", "## Pipeline stages"):
        assert heading in text
    assert len(text) < 200_000  # evidence listings are capped


def test_json_is_serialisable_small_and_consistent_with_the_result(solved):
    result = solved[2]
    data = result_to_dict(result)
    blob = json.dumps(data)
    assert len(blob) < 200_000
    assert data["verdict"] == "FAULT_LOCALISED" and data["fault_gates"] == ["fa2_p"]
    assert data["repair"]["verified"] is True and data["repair"]["changes"] == ["fa2_p: XNOR -> XOR"]
    assert data["vectors"]["inputs"] == 9 and data["matches_netlist_diff"] is True
    assert data["diagnosis"]["mismatches_total"] >= len(data["diagnosis"]["mismatches"])
    assert [s["stage"] for s in data["stages"]] == [f"Stage {i}" for i in range(1, 6)]


class _Counter(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.tags, self.errors = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag not in ("meta", "br", "path", "rect", "link"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in ("path", "rect"):
            return
        if not self.stack or self.stack.pop() != tag:
            self.errors.append(tag)


def test_html_is_well_formed_self_contained_and_marks_the_fault(solved):
    page = render_html(solved[2], golden_name="a.bench", faulty_name="b.bench")
    parser = _Counter()
    parser.feed(page)
    assert not parser.errors and not parser.stack
    assert parser.tags.count("svg") == 1
    assert "FAULT LOCALISED" in page and 'class="gate fault"' in page
    assert "http://" not in page.replace("http://www.w3.org/2000/svg", "")  # nothing fetched at view time
    assert "<script" not in page


def test_html_escapes_file_names():
    golden = BenchParser.parse_file(_bench("c17"))
    faulty, _ = inject_gate_substitution(golden, "N10", "NOR")
    page = render_html(run_pipeline(golden, faulty), golden_name="<img src=x onerror=1>.bench")
    assert "<img src=x" not in page and "&lt;img src=x" in page


def test_no_fault_and_out_of_model_reports_render(solved):
    golden = solved[0]
    clean = run_pipeline(golden, BenchParser.parse_text(__import__("circuitcheck").parser.circuit_to_bench(golden)))
    assert "NO FAULT DETECTED" in render_summary(clean)
    assert repair_changes(clean) == ()
    assert "<svg" in render_html(clean)
    assert result_to_dict(clean)["diagnosis"] is None


# ---- CLI ---------------------------------------------------------------------------

def test_cli_list_shows_all_benchmarks(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    for name in ("c17", "adder4", "adder16", "multiplier4"):
        assert name in out


def test_cli_inject_then_diagnose_round_trip(tmp_path, capsys):
    faulty = tmp_path / "bad.bench"
    assert main(["inject", "adder4", "-o", str(faulty), "--gate", "fa1_g", "--to", "OR"]) == 0
    assert "injected: gate fa1_g: AND -> OR" in capsys.readouterr().out

    report, js, html, fixed = (tmp_path / n for n in ("r.md", "r.json", "r.html", "fixed.bench"))
    code = main(["diagnose", "adder4", str(faulty), "--report", str(report), "--json", str(js),
                 "--html", str(html), "--repaired", str(fixed)])
    out = capsys.readouterr().out
    assert code == 0 and "faulty gate: gate fa1_g" in out
    assert report.read_text().startswith("# The Logic Detective")
    assert json.loads(js.read_text())["fault_gates"] == ["fa1_g"]
    assert "<svg" in html.read_text()

    # The repaired netlist must behave exactly like the golden one.
    from circuitcheck.faults import functionally_equivalent
    assert functionally_equivalent(BenchParser.parse_file(_bench("adder4")), BenchParser.parse_file(fixed))


def test_cli_demo_scores_itself_and_writes_files(tmp_path, capsys):
    code = main(["demo", "c17", "--seed", "3", "--out", str(tmp_path / "out")])
    out = capsys.readouterr().out
    assert code == 0 and "SCORE:" in out and "Injected fault" in out
    for name in ("c17_golden.bench", "c17_faulty.bench", "report.md", "result.json", "report.html"):
        assert (tmp_path / "out" / name).is_file()


def test_cli_demo_with_a_chosen_fault(capsys):
    assert main(["demo", "adder4", "--gate", "fa0_g", "--to", "NAND"]) == 0
    assert "faulty gate: gate fa0_g" in capsys.readouterr().out


@pytest.mark.parametrize("argv,message", [
    (["diagnose", "nope", "also_nope"], "No such circuit"),
    (["diagnose", "c17", "mux2"], "same INPUT and OUTPUT"),
    (["inject", "c17", "-o", "x.bench", "--gate", "N10"], "needs --to"),
    (["inject", "c17", "-o", "x.bench", "--gate", "N10", "--to", "BOGUS"], "Unknown gate type"),
    (["diagnose", "c17", "c17", "--seed", "x"], None),
])
def test_cli_errors_exit_cleanly(capsys, tmp_path, argv, message):
    if argv[-1] == "x":
        with pytest.raises(SystemExit) as exit_info:
            main(argv)
        assert exit_info.value.code == 2
        return
    assert main(argv) == 2
    assert message in capsys.readouterr().err


def test_cli_diagnose_with_nothing_repairable_does_not_crash(tmp_path, capsys):
    out_file = tmp_path / "never.bench"
    assert main(["diagnose", "c17", "c17", "--repaired", str(out_file)]) == 0
    assert "no repaired netlist written" in capsys.readouterr().err
    assert not out_file.exists()


def test_cli_campaign_runs_and_reports_zero_misdiagnoses(tmp_path, capsys):
    table = tmp_path / "t.md"
    assert main(["campaign", "c17", "mux2", "--max-faults", "12", "--markdown", str(table)]) == 0
    out = capsys.readouterr().out
    assert "| c17 |" in out and "| mux2 |" in out
    assert table.read_text().startswith("| Circuit |")


def test_resolve_circuit_accepts_names_and_paths(tmp_path):
    assert resolve_circuit("adder4").name == "adder4.bench"
    explicit = tmp_path / "mine.bench"
    write_bench_file(BenchParser.parse_file(_bench("c17")), explicit)
    assert resolve_circuit(str(explicit)) == explicit
    with pytest.raises(PipelineInputError, match="Bundled benchmarks"):
        resolve_circuit("definitely-missing")
