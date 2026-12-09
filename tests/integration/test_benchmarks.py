"""Each benchmark circuit must compute the function its name promises.

The benchmarks are the ground truth for every later test, so they are checked
against plain Python arithmetic rather than against themselves.
"""

import importlib.util
import random
from itertools import product
from pathlib import Path

import pytest

from circuitcheck import BenchParser
from circuitcheck.simulation import CircuitSimulator

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "datasets" / "benchmarks"


def run(circuit, **values):
    result = CircuitSimulator.simulate(circuit, {k: bool(v) for k, v in values.items()})
    return {signal.name: int(value) for signal, value in result.output_values.items()}


def bits(prefix, value, width):
    return {f"{prefix}{i}": (value >> i) & 1 for i in range(width)}


def collect(outputs, prefix, width):
    return sum(outputs[f"{prefix}{i}"] << i for i in range(width))


def test_c17_matches_the_iscas_equations(load):
    nand = lambda a, b: 1 - (a & b)
    for n1, n2, n3, n6, n7 in product((0, 1), repeat=5):
        n10, n11 = nand(n1, n3), nand(n3, n6)
        n16, n19 = nand(n2, n11), nand(n11, n7)
        out = run(load("c17"), N1=n1, N2=n2, N3=n3, N6=n6, N7=n7)
        assert out == {"N22": nand(n10, n16), "N23": nand(n16, n19)}


def test_mux2(load):
    for a, b, s in product((0, 1), repeat=3):
        assert run(load("mux2"), A=a, B=b, S=s) == {"Y": b if s else a}


def test_mux4(load):
    for d in product((0, 1), repeat=4):
        for s1, s0 in product((0, 1), repeat=2):
            out = run(load("mux4"), D0=d[0], D1=d[1], D2=d[2], D3=d[3], S0=s0, S1=s1)
            assert out == {"Y": d[s1 * 2 + s0]}


def test_decoder_is_one_hot(load):
    for a, b, c in product((0, 1), repeat=3):
        out = run(load("decoder3to8"), A=a, B=b, C=c)
        assert out == {f"Y{i}": int(i == a * 4 + b * 2 + c) for i in range(8)}


def test_parity8(load):
    for value in range(256):
        assert run(load("parity8"), **bits("X", value, 8)) == {"PAR": bin(value).count("1") % 2}


def test_comparator4(load):
    for a, b in product(range(16), repeat=2):
        out = run(load("comparator4"), **bits("A", a, 4), **bits("B", b, 4))
        assert out == {"GT": int(a > b), "EQ": int(a == b), "LT": int(a < b)}


def test_adder4_exhaustive(load):
    for a, b, cin in product(range(16), range(16), (0, 1)):
        out = run(load("adder4"), **bits("A", a, 4), **bits("B", b, 4), CIN=cin)
        assert collect(out, "S", 4) + (out["COUT"] << 4) == a + b + cin


@pytest.mark.parametrize("name,width", [("adder8", 8), ("adder16", 16)])
def test_wide_adders_on_corners_and_random_values(load, name, width):
    rng = random.Random(11)
    top = (1 << width) - 1
    cases = [(0, 0, 0), (top, top, 1), (top, 1, 0), (1, top, 1), (top, 0, 1)]
    cases += [(rng.randrange(top + 1), rng.randrange(top + 1), rng.randrange(2)) for _ in range(300)]
    for a, b, cin in cases:
        out = run(load(name), **bits("A", a, width), **bits("B", b, width), CIN=cin)
        assert collect(out, "S", width) + (out["COUT"] << width) == a + b + cin


def test_multiplier4_exhaustive(load):
    for a, b in product(range(16), repeat=2):
        out = run(load("multiplier4"), **bits("A", a, 4), **bits("B", b, 4))
        assert collect(out, "P", 8) == a * b


def test_committed_files_match_the_generator():
    spec = importlib.util.spec_from_file_location("generate_benchmarks", ROOT / "datasets" / "generate_benchmarks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = {p.stem for p in BENCH.glob("*.bench")}
    assert committed == set(module.BENCHMARKS)
    for name, (factory, _) in module.BENCHMARKS.items():
        expected = factory()
        actual = BenchParser.parse_file(BENCH / f"{name}.bench")
        assert actual.gates == expected.gates
        assert actual.primary_inputs == expected.primary_inputs
        assert actual.primary_outputs == expected.primary_outputs
