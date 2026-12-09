"""Generate the benchmark circuits in datasets/benchmarks/.

Run from the repository root:  python datasets/generate_benchmarks.py

The circuits are built from the BENCH subset CircuitCheck supports. c17 is the
ISCAS-85 circuit with its nets renamed (identifiers must start with a letter);
every other circuit is generated here so its intended function is known and is
checked by tests/integration/test_benchmarks.py.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from circuitcheck import BenchParser, Circuit, Gate, GateType, Signal  # noqa: E402
from circuitcheck.parser import write_bench_file  # noqa: E402

OUT = ROOT / "datasets" / "benchmarks"


class Builder:
    def __init__(self) -> None:
        self.inputs: list[str] = []
        self.outputs: list[str] = []
        self.gates: list[Gate] = []

    def input(self, name: str) -> str:
        self.inputs.append(name)
        return name

    def output(self, name: str) -> str:
        self.outputs.append(name)
        return name

    def gate(self, kind: str, name: str, *inputs: str) -> str:
        self.gates.append(Gate.create(GateType(kind), name, inputs))
        return name

    def build(self) -> Circuit:
        return Circuit(
            [Signal(n) for n in self.inputs],
            [Signal(n) for n in self.outputs],
            list(self.gates),
        )


def full_adder(b: Builder, tag: str, x: str, y: str, cin: str) -> tuple[str, str]:
    p = b.gate("XOR", f"{tag}_p", x, y)
    g = b.gate("AND", f"{tag}_g", x, y)
    s = b.gate("XOR", f"{tag}_s", p, cin)
    h = b.gate("AND", f"{tag}_h", p, cin)
    return s, b.gate("OR", f"{tag}_c", g, h)


def add_bits(b: Builder, tag: str, xs: list, ys: list) -> tuple[list, str | None]:
    """Ripple-add two equal-length bit lists; ``None`` is a constant 0."""
    sums, carry = [], None
    for k, (x, y) in enumerate(zip(xs, ys)):
        bits = [v for v in (x, y, carry) if v is not None]
        if len(bits) == 0:
            sums.append(None)
            carry = None
        elif len(bits) == 1:
            sums.append(bits[0])
            carry = None
        elif len(bits) == 2:
            sums.append(b.gate("XOR", f"{tag}_s{k}", *bits))
            carry = b.gate("AND", f"{tag}_c{k}", *bits)
        else:
            sums.append(None)
            sums[-1], carry = full_adder(b, f"{tag}_{k}", *bits)
    return sums, carry


def c17() -> Circuit:
    b = Builder()
    for n in ("N1", "N2", "N3", "N6", "N7"):
        b.input(n)
    b.output("N22")
    b.output("N23")
    b.gate("NAND", "N10", "N1", "N3")
    b.gate("NAND", "N11", "N3", "N6")
    b.gate("NAND", "N16", "N2", "N11")
    b.gate("NAND", "N19", "N11", "N7")
    b.gate("NAND", "N22", "N10", "N16")
    b.gate("NAND", "N23", "N16", "N19")
    return b.build()


def mux2() -> Circuit:
    b = Builder()
    a, c, s = b.input("A"), b.input("B"), b.input("S")
    b.output("Y")
    ns = b.gate("NOT", "nS", s)
    t0 = b.gate("AND", "t0", a, ns)
    t1 = b.gate("AND", "t1", c, s)
    b.gate("OR", "Y", t0, t1)
    return b.build()


def mux4() -> Circuit:
    b = Builder()
    d = [b.input(f"D{i}") for i in range(4)]
    s0, s1 = b.input("S0"), b.input("S1")
    b.output("Y")
    n0, n1 = b.gate("NOT", "nS0", s0), b.gate("NOT", "nS1", s1)
    terms = []
    for i, (x0, x1) in enumerate(((n0, n1), (s0, n1), (n0, s1), (s0, s1))):
        terms.append(b.gate("AND", f"t{i}", d[i], x0, x1))
    b.gate("OR", "Y", *terms)
    return b.build()


def decoder3to8() -> Circuit:
    b = Builder()
    a, c, d = b.input("A"), b.input("B"), b.input("C")
    na, nb, nc = b.gate("NOT", "nA", a), b.gate("NOT", "nB", c), b.gate("NOT", "nC", d)
    for i in range(8):
        picks = [(a if i & 4 else na), (c if i & 2 else nb), (d if i & 1 else nc)]
        b.output(b.gate("AND", f"Y{i}", *picks))
    return b.build()


def parity8() -> Circuit:
    b = Builder()
    level = [b.input(f"X{i}") for i in range(8)]
    b.output("PAR")
    n = 0
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            name = "PAR" if len(level) == 2 else f"x{n}"
            nxt.append(b.gate("XOR", name, level[i], level[i + 1]))
            n += 1
        level = nxt
    return b.build()


def comparator4() -> Circuit:
    b = Builder()
    a = [b.input(f"A{i}") for i in range(4)]
    c = [b.input(f"B{i}") for i in range(4)]
    for name in ("GT", "EQ", "LT"):
        b.output(name)
    eq = [b.gate("XNOR", f"eq{i}", a[i], c[i]) for i in range(4)]
    nb = [b.gate("NOT", f"nb{i}", c[i]) for i in range(4)]
    gt = [b.gate("AND", f"gt{i}", a[i], nb[i]) for i in range(4)]
    b.gate("AND", "EQ", *eq)
    t1 = b.gate("AND", "u1", eq[3], gt[2])
    t2 = b.gate("AND", "u2", eq[3], eq[2], gt[1])
    t3 = b.gate("AND", "u3", eq[3], eq[2], eq[1], gt[0])
    b.gate("OR", "GT", gt[3], t1, t2, t3)
    b.gate("NOR", "LT", "GT", "EQ")
    return b.build()


def ripple_adder(bits: int) -> Circuit:
    b = Builder()
    a = [b.input(f"A{i}") for i in range(bits)]
    c = [b.input(f"B{i}") for i in range(bits)]
    carry = b.input("CIN")
    for i in range(bits):
        s, carry = full_adder(b, f"fa{i}", a[i], c[i], carry)
        b.output(b.gate("BUF", f"S{i}", s))
    b.output(b.gate("BUF", "COUT", carry))
    return b.build()


def multiplier4() -> Circuit:
    b = Builder()
    a = [b.input(f"A{i}") for i in range(4)]
    x = [b.input(f"B{i}") for i in range(4)]
    pp = [[b.gate("AND", f"pp{i}_{j}", a[j], x[i]) for j in range(4)] for i in range(4)]
    acc: dict[int, str | None] = {j: pp[0][j] for j in range(4)}
    for i in range(1, 4):
        xs = [acc.get(i + j) for j in range(4)]
        ys = [pp[i][j] for j in range(4)]
        sums, carry = add_bits(b, f"r{i}", xs, ys)
        for j in range(4):
            acc[i + j] = sums[j]
        acc[i + 4] = carry
    for w in range(8):
        b.output(b.gate("BUF", f"P{w}", acc[w]))
    return b.build()


BENCHMARKS = {
    "c17": (c17, "ISCAS-85 c17 (nets renamed N1..N23)"),
    "mux2": (mux2, "2-to-1 multiplexer"),
    "mux4": (mux4, "4-to-1 multiplexer"),
    "decoder3to8": (decoder3to8, "3-to-8 decoder"),
    "parity8": (parity8, "8-input parity tree"),
    "comparator4": (comparator4, "4-bit magnitude comparator (GT, EQ, LT)"),
    "adder4": (lambda: ripple_adder(4), "4-bit ripple-carry adder"),
    "multiplier4": (multiplier4, "4x4 array multiplier, 8-bit product"),
    "adder8": (lambda: ripple_adder(8), "8-bit ripple-carry adder (17 inputs)"),
    "adder16": (lambda: ripple_adder(16), "16-bit ripple-carry adder (33 inputs)"),
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (factory, description) in BENCHMARKS.items():
        circuit = factory()
        path = write_bench_file(circuit, OUT / f"{name}.bench", title=f"{description}\nGenerated by datasets/generate_benchmarks.py")
        reread = BenchParser.parse_file(path)
        assert [g.output for g in reread.gates] == [g.output for g in circuit.gates]
        print(f"{name:12s} inputs={len(circuit.primary_inputs):2d} outputs={len(circuit.primary_outputs):2d} gates={len(circuit.gates):3d}")


if __name__ == "__main__":
    main()
