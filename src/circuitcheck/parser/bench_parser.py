"""Parser for CircuitCheck's documented BENCH combinational subset."""

from pathlib import Path
import re
from typing import Iterable

from circuitcheck.core import Circuit, Gate, GateType, Signal


class BenchParseError(ValueError):
    """A BENCH syntax or circuit-validation error with optional source location."""

    def __init__(self, message: str, line_number: int | None = None):
        self.message = message
        self.line_number = line_number
        prefix = f"Line {line_number}: " if line_number is not None else ""
        super().__init__(prefix + message)


_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
_DECLARATION_RE = re.compile(rf"^(INPUT|OUTPUT)\s*\(\s*({_IDENTIFIER})\s*\)\s*$", re.IGNORECASE)
_GATE_RE = re.compile(rf"^({_IDENTIFIER})\s*=\s*({_IDENTIFIER})\s*\((.*)\)\s*$")
_SUPPORTED_GATES = {gate.value: gate for gate in GateType}


class BenchParser:
    """Parse BENCH text or files into a validated :class:`Circuit`."""

    @classmethod
    def parse_file(cls, path: str | Path) -> Circuit:
        source = Path(path)
        try:
            content = source.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise BenchParseError(f"Could not read BENCH file '{source}': {exc}") from exc
        return cls.parse_text(content)

    @classmethod
    def parse_text(cls, text: str) -> Circuit:
        if not isinstance(text, str):
            raise TypeError("BENCH input must be text")
        primary_inputs: list[Signal] = []
        primary_outputs: list[Signal] = []
        gates: list[Gate] = []
        input_lines: dict[Signal, int] = {}
        output_lines: dict[Signal, int] = {}
        driver_lines: dict[Signal, int] = {}

        for line_number, original_line in enumerate(text.splitlines(), start=1):
            line = cls._remove_comment(original_line).strip()
            if not line:
                continue

            declaration = _DECLARATION_RE.fullmatch(line)
            if declaration:
                kind, name = declaration.groups()
                signal = cls._make_signal(name, line_number)
                target = primary_inputs if kind.upper() == "INPUT" else primary_outputs
                seen = input_lines if kind.upper() == "INPUT" else output_lines
                if signal in seen:
                    raise BenchParseError(
                        f"Duplicate {kind.upper()} declaration for '{name}' "
                        f"(first declared on line {seen[signal]})",
                        line_number,
                    )
                seen[signal] = line_number
                target.append(signal)
                continue

            gate_match = _GATE_RE.fullmatch(line)
            if gate_match:
                output_name, gate_name, raw_inputs = gate_match.groups()
                gate_key = gate_name.upper()
                if gate_key not in _SUPPORTED_GATES:
                    raise BenchParseError(
                        f"Unsupported gate type '{gate_name}'", line_number
                    )
                output = cls._make_signal(output_name, line_number)
                if output in driver_lines:
                    raise BenchParseError(
                        f"Duplicate gate output driver for '{output_name}' "
                        f"(first driven on line {driver_lines[output]})",
                        line_number,
                    )
                if output in input_lines:
                    raise BenchParseError(
                        f"Primary input '{output_name}' is also driven by a gate "
                        f"(declared on line {input_lines[output]})",
                        line_number,
                    )
                names = cls._parse_input_list(raw_inputs, line_number)
                input_signals = tuple(cls._make_signal(name, line_number) for name in names)
                gate_type = _SUPPORTED_GATES[gate_key]
                try:
                    gate = Gate(gate_type, output, input_signals)
                except (TypeError, ValueError) as exc:
                    raise BenchParseError(str(exc), line_number) from exc
                driver_lines[output] = line_number
                gates.append(gate)
                continue

            # Give a specific error for declaration/gate-like constructs that failed grammar.
            if re.match(r"^(INPUT|OUTPUT)\b", line, re.IGNORECASE):
                raise BenchParseError(
                    "Malformed declaration; expected INPUT(name) or OUTPUT(name)",
                    line_number,
                )
            if "=" in line:
                left, _, right = line.partition("=")
                if not re.fullmatch(_IDENTIFIER, left.strip()):
                    raise BenchParseError("Invalid gate output identifier", line_number)
                if "(" in right:
                    gate_name = right.split("(", 1)[0].strip()
                    if gate_name and re.fullmatch(_IDENTIFIER, gate_name):
                        if gate_name.upper() not in _SUPPORTED_GATES:
                            raise BenchParseError(
                                f"Unsupported gate type '{gate_name}'", line_number
                            )
                raise BenchParseError(
                    "Malformed gate statement; expected signal = GATE(inputs)",
                    line_number,
                )
            raise BenchParseError("Unrecognized BENCH statement", line_number)

        # Resolve references and detect cycles in one validated model construction.
        try:
            return Circuit(primary_inputs, primary_outputs, gates)
        except ValueError as exc:
            message = str(exc)
            match = re.search(r"'([^']+)'", message)
            related_line = None
            if match:
                name = match.group(1)
                signal = Signal(name) if re.fullmatch(_IDENTIFIER, name) else None
                if signal is not None:
                    related_line = driver_lines.get(signal)
                    if related_line is None:
                        related_line = next(
                            (
                                line_no
                                for gate in gates
                                if signal in gate.inputs
                                for line_no in [driver_lines[gate.output]]
                            ),
                            None,
                        )
                    if related_line is None:
                        related_line = output_lines.get(signal)
            raise BenchParseError(message, related_line) from exc

    @staticmethod
    def _remove_comment(line: str) -> str:
        """Remove BENCH '*' and '#' comments (the supported syntax has no strings)."""
        comment_positions = [position for marker in ("*", "#")
                             if (position := line.find(marker)) >= 0]
        return line[:min(comment_positions)] if comment_positions else line

    @staticmethod
    def _make_signal(name: str, line_number: int) -> Signal:
        try:
            return Signal(name)
        except ValueError as exc:
            raise BenchParseError(str(exc), line_number) from exc

    @staticmethod
    def _parse_input_list(raw: str, line_number: int) -> list[str]:
        if not raw.strip():
            raise BenchParseError("Gate input list cannot be empty", line_number)
        names = [part.strip() for part in raw.split(",")]
        if any(not re.fullmatch(_IDENTIFIER, name) for name in names):
            raise BenchParseError(
                "Invalid gate input list; expected comma-separated signal identifiers",
                line_number,
            )
        return names
