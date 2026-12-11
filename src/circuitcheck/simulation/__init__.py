"""Stage 2 simulation and exhaustive test-vector functionality."""

from .logic import GateEvaluationError, evaluate_gate
from .comparison import (
    CircuitComparisonError, CircuitComparisonResult, TestCaseComparison, compare_circuits,
)
from .simulator import CircuitSimulator, SimulationError, SimulationResult
from .fault_simulator import FaultAwareCircuitSimulator
from .vectors import (
    ExpectedOutput,
    TestVector,
    TestVectorError,
    generate_expected_outputs,
    generate_pattern_test_vectors,
    generate_random_test_vectors,
    generate_test_vectors,
    validate_test_vectors,
)

__all__ = [
    "CircuitSimulator",
    "CircuitComparisonError",
    "CircuitComparisonResult",
    "ExpectedOutput",
    "FaultAwareCircuitSimulator",
    "GateEvaluationError",
    "SimulationError",
    "SimulationResult",
    "TestVector",
    "TestVectorError",
    "TestCaseComparison",
    "evaluate_gate",
    "generate_expected_outputs",
    "generate_pattern_test_vectors",
    "generate_random_test_vectors",
    "compare_circuits",
    "generate_test_vectors",
    "validate_test_vectors",
]
