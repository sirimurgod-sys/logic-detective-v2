"""BENCH writer: parse -> write -> parse must be lossless."""

from pathlib import Path

import pytest

from circuitcheck import BenchParser
from circuitcheck.parser import circuit_to_bench, write_bench_file

ROOT = Path(__file__).resolve().parents[2] / "datasets"
FILES = sorted(ROOT.glob("*/*.bench"))


def test_there_are_files_to_round_trip():
    assert len(FILES) >= 10


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_round_trip_preserves_everything(path):
    original = BenchParser.parse_file(path)
    again = BenchParser.parse_text(circuit_to_bench(original))
    assert again.primary_inputs == original.primary_inputs
    assert again.primary_outputs == original.primary_outputs
    assert again.gates == original.gates


def test_title_becomes_comment_lines_and_is_ignored_by_the_parser():
    original = BenchParser.parse_file(ROOT / "samples" / "half_adder.bench")
    text = circuit_to_bench(original, title="line one\nline two")
    assert text.startswith("* line one\n* line two\n")
    assert BenchParser.parse_text(text).gates == original.gates


def test_write_file_creates_parent_folders_and_uses_lf(tmp_path):
    original = BenchParser.parse_file(ROOT / "samples" / "half_adder.bench")
    target = write_bench_file(original, tmp_path / "deep" / "dir" / "out.bench")
    assert target.exists()
    assert b"\r" not in target.read_bytes()
    assert BenchParser.parse_file(target).gates == original.gates


def test_rejects_non_circuits():
    with pytest.raises(TypeError):
        circuit_to_bench("not a circuit")  # type: ignore[arg-type]
