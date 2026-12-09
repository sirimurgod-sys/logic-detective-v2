"""Result types returned by the integrated pipeline."""

from dataclasses import dataclass
from enum import Enum

from circuitcheck.core import Circuit
from circuitcheck.diagnosis import DiagnosisResult, FaultHypothesis
from circuitcheck.repair import RepairResult
from circuitcheck.simulation import CircuitComparisonResult
from circuitcheck.verification import FinalVerificationResult

from .config import PipelineConfig


class PipelineInputError(ValueError):
    """The circuits cannot be compared (unreadable file, mismatched interfaces, ...)."""


class Verdict(str, Enum):
    NO_FAULT_DETECTED = "NO_FAULT_DETECTED"
    FAULT_LOCALISED = "FAULT_LOCALISED"
    FAULT_AMBIGUOUS = "FAULT_AMBIGUOUS"
    OUT_OF_MODEL = "OUT_OF_MODEL"


@dataclass(frozen=True, slots=True)
class StageRecord:
    stage: str
    name: str
    status: str  # "ok", "skipped" or "warning"
    detail: str
    seconds: float


@dataclass(frozen=True, slots=True)
class VectorUsage:
    mode: str  # "exhaustive" or "sampled"
    input_count: int
    detection: int
    training: int
    fresh: int
    holdout: int


@dataclass(frozen=True, slots=True)
class PipelineResult:
    verdict: Verdict
    golden: Circuit
    faulty: Circuit
    config: PipelineConfig
    usage: VectorUsage
    detection: CircuitComparisonResult
    diagnosis: DiagnosisResult | None
    repair: RepairResult | None
    final_verification: FinalVerificationResult | None
    exhaustive_equivalent: bool | None
    localised: tuple[FaultHypothesis, ...]
    netlist_diff: tuple[str, ...]
    stages: tuple[StageRecord, ...]
    notes: tuple[str, ...]

    @property
    def fault_gates(self) -> tuple[str, ...]:
        """Distinct candidate gate outputs, best-ranked first."""
        return tuple(dict.fromkeys(h.gate_output.name for h in self.localised))

    @property
    def confidence(self) -> str | None:
        """How firmly the fault *location* is pinned down: high, medium, low or None.

        High means exactly one gate explains every observation. This is a statement
        about the evidence inside the single-gate-substitution model, not a
        probability.
        """
        count = len(self.fault_gates)
        if count == 0:
            return None
        return "high" if count == 1 else "medium" if count == 2 else "low"

    @property
    def confidence_basis(self) -> str | None:
        count = len(self.fault_gates)
        if count == 0:
            return None
        text = ("one gate explains every observation; all other substitutions were contradicted"
                if count == 1 else f"{count} different gates fit the observations equally well")
        if self.usage.mode == "exhaustive":
            text += f"; all 2^{self.usage.input_count} input combinations were observed"
        else:
            text += "; evidence is sampled"
        return text

    @property
    def repaired(self) -> bool:
        return self.repair is not None and self.repair.accepted

    @property
    def repair_verified(self) -> bool:
        """Repair accepted and independently confirmed, with nothing contradicting it."""
        if not self.repaired:
            return False
        if self.exhaustive_equivalent is False:
            return False
        if self.final_verification is not None and not self.final_verification.passed:
            return False
        return self.final_verification is not None or self.exhaustive_equivalent is True

    @property
    def matches_netlist_diff(self) -> bool | None:
        """Cross-check with a plain netlist diff; ``None`` when it cannot be judged."""
        if self.verdict is not Verdict.FAULT_LOCALISED or len(self.netlist_diff) != 1:
            return None
        return self.netlist_diff[0].startswith(f"{self.fault_gates[0]}: ")
