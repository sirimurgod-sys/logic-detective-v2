"""Stage 2 simulation and exhaustive test-vector functionality."""

from .logic import GateEvaluationError, evaluate_gate
from .simulator import CircuitSimulator, SimulationError, SimulationResult
from .vectors import (
    ExpectedOutput,
    TestVector,
    TestVectorError,
    generate_expected_outputs,
    generate_test_vectors,
    validate_test_vectors,
)

__all__ = [
    "CircuitSimulator",
    "ExpectedOutput",
    "GateEvaluationError",
    "SimulationError",
    "SimulationResult",
    "TestVector",
    "TestVectorError",
    "evaluate_gate",
    "generate_expected_outputs",
    "generate_test_vectors",
    "validate_test_vectors",
]
