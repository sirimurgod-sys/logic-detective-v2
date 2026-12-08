"""Gate definitions for supported combinational BENCH primitives."""

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from .signal import Signal


class GateType(str, Enum):
    AND = "AND"
    NAND = "NAND"
    OR = "OR"
    NOR = "NOR"
    XOR = "XOR"
    XNOR = "XNOR"
    NOT = "NOT"
    BUF = "BUF"
    BUFF = "BUFF"

    @property
    def is_unary(self) -> bool:
        return self in {GateType.NOT, GateType.BUF, GateType.BUFF}


@dataclass(frozen=True, slots=True)
class Gate:
    """A single gate, its output net, and ordered input nets."""

    gate_type: GateType
    output: Signal
    inputs: tuple[Signal, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.gate_type, GateType):
            raise TypeError("gate_type must be a GateType")
        if not isinstance(self.output, Signal):
            raise TypeError("output must be a Signal")
        normalized = tuple(self.inputs)
        if not all(isinstance(item, Signal) for item in normalized):
            raise TypeError("all gate inputs must be Signal instances")
        if self.gate_type.is_unary and len(normalized) != 1:
            raise ValueError(f"{self.gate_type.value} requires exactly one input")
        if not self.gate_type.is_unary and len(normalized) < 2:
            raise ValueError(f"{self.gate_type.value} requires at least two inputs")
        object.__setattr__(self, "inputs", normalized)

    @classmethod
    def create(
        cls, gate_type: GateType, output: str, inputs: Iterable[str]
    ) -> "Gate":
        return cls(gate_type, Signal(output), tuple(Signal(name) for name in inputs))
