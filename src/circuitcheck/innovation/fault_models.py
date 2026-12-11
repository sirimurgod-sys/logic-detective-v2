"""Reusable fault descriptors and stuck-at hypothesis generation.

This module deliberately does not assume a particular Circuit class. The
integration layer supplies an `apply_faults(golden_circuit, faults)` callback
that returns a candidate circuit compatible with the project's simulator.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product
from typing import Callable, Iterable, Sequence, Any


@dataclass(frozen=True, order=True)
class FaultDescriptor:
    """A logical fault at a net/site; physical coordinates are not implied."""
    site: str
    mode: str
    value: int

    def __post_init__(self) -> None:
        if not self.site or not self.site.strip():
            raise ValueError("site must be a non-empty logical net/gate identifier")
        if self.mode not in {"stuck_at"}:
            raise ValueError("mode must be 'stuck_at'")
        if self.value not in (0, 1):
            raise ValueError("stuck-at value must be 0 or 1")

    @property
    def label(self) -> str:
        return f"{self.site}:SA{self.value}"


@dataclass(frozen=True)
class FaultHypothesis:
    """One candidate explanation; faults may contain one or several defects."""
    label: str
    faults: tuple[FaultDescriptor, ...]
    candidate_circuit: Any = None

    def __post_init__(self) -> None:
        if not self.label:
            raise ValueError("hypothesis label must be non-empty")
        if not self.faults:
            raise ValueError("a hypothesis must contain at least one fault")
        sites = [f.site for f in self.faults]
        if len(sites) != len(set(sites)):
            raise ValueError("a hypothesis cannot assign multiple faults to one site")


def generate_stuck_at_hypotheses(
    candidate_sites: Iterable[str],
    *,
    max_simultaneous_faults: int = 1,
    max_hypotheses: int = 10_000,
    apply_faults: Callable[[Any, tuple[FaultDescriptor, ...]], Any] | None = None,
    golden_circuit: Any = None,
) -> tuple[FaultHypothesis, ...]:
    """Generate bounded SA0/SA1 candidates over logical sites.

    For k=1 this creates the single stuck-at fault set. For k=2 it adds
    two-site combinations. Generation is deterministic and capped before
    allocating candidate circuits. `apply_faults` is optional so the model
    can also be used as a pure hypothesis catalogue.
    """
    sites = tuple(dict.fromkeys(str(s).strip() for s in candidate_sites if str(s).strip()))
    if max_simultaneous_faults < 1:
        raise ValueError("max_simultaneous_faults must be >= 1")
    if max_hypotheses < 1:
        raise ValueError("max_hypotheses must be >= 1")
    if max_simultaneous_faults > len(sites):
        max_simultaneous_faults = len(sites)

    out: list[FaultHypothesis] = []
    for count in range(1, max_simultaneous_faults + 1):
        for selected_sites in combinations(sites, count):
            for polarities in product((0, 1), repeat=count):
                faults = tuple(FaultDescriptor(site, "stuck_at", bit)
                               for site, bit in zip(selected_sites, polarities))
                label = " + ".join(f.label for f in faults)
                candidate = apply_faults(golden_circuit, faults) if apply_faults else None
                out.append(FaultHypothesis(label, faults, candidate))
                if len(out) >= max_hypotheses:
                    return tuple(out)
    return tuple(out)


def hypothesis_fault_count(hypothesis: FaultHypothesis) -> int:
    return len(hypothesis.faults)
