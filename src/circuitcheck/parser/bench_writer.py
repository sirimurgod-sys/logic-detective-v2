"""Serialise a Circuit back to the supported BENCH subset."""

from pathlib import Path

from circuitcheck.core import Circuit


def circuit_to_bench(circuit: Circuit, *, title: str | None = None) -> str:
    """Return BENCH text that ``BenchParser.parse_text`` reads back identically.

    Gates are written in the circuit's declaration order, so a parse/write round
    trip preserves gate order and therefore the topological order.
    """
    if not isinstance(circuit, Circuit):
        raise TypeError("circuit must be a Circuit instance")
    lines: list[str] = []
    if title:
        lines.extend(f"* {line}" for line in title.splitlines())
        lines.append("")
    lines.extend(f"INPUT({signal.name})" for signal in circuit.primary_inputs)
    lines.append("")
    lines.extend(f"OUTPUT({signal.name})" for signal in circuit.primary_outputs)
    lines.append("")
    for gate in circuit.gates:
        arguments = ", ".join(signal.name for signal in gate.inputs)
        lines.append(f"{gate.output.name} = {gate.gate_type.value}({arguments})")
    return "\n".join(lines) + "\n"


def write_bench_file(circuit: Circuit, path: str | Path, *, title: str | None = None) -> Path:
    """Write ``circuit`` to ``path`` (UTF-8, LF line endings) and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(circuit_to_bench(circuit, title=title), encoding="utf-8", newline="\n")
    return target
