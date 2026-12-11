
import pytest

from circuitcheck.core import Circuit, Signal, Gate, GateType
from circuitcheck.simulation import CircuitSimulator
from circuitcheck.simulation.fault_simulator import FaultAwareCircuitSimulator
from circuitcheck.simulation.simulator import SimulationError
from circuitcheck.innovation.fault_models import FaultDescriptor


def make_two_gate_circuit():
    return Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("N2")],
        gates=[
            Gate.create(GateType.AND, "N1", ["A", "B"]),
            Gate.create(GateType.AND, "N2", ["N1", "A"]),
        ],
    )


def test_sa0_forces_signal_to_zero():
    circuit = make_two_gate_circuit()
    result = FaultAwareCircuitSimulator.simulate(
        circuit,
        {"A": True, "B": True},
        [FaultDescriptor("N1", "stuck_at", 0)],
    )
    assert result.get_value("N1") is False
    assert result.get_value("N2") is False


def test_sa1_forces_signal_to_one():
    circuit = make_two_gate_circuit()
    result = FaultAwareCircuitSimulator.simulate(
        circuit,
        {"A": False, "B": True},
        [FaultDescriptor("N1", "stuck_at", 1)],
    )
    assert result.get_value("N1") is True
    assert result.get_value("N2") is False


def test_internal_fault_propagates_downstream():
    circuit = make_two_gate_circuit()
    result = FaultAwareCircuitSimulator.simulate(
        circuit,
        {"A": True, "B": True},
        [FaultDescriptor("N1", "stuck_at", 0)],
    )
    assert result.get_value("N2") is False


def test_fault_simulation_does_not_mutate_original_circuit():
    circuit = make_two_gate_circuit()
    original_gates = list(circuit.gates)

    FaultAwareCircuitSimulator.simulate(
        circuit,
        {"A": True, "B": True},
        [FaultDescriptor("N1", "stuck_at", 0)],
    )

    assert circuit.gates == original_gates
    assert CircuitSimulator.simulate(
        circuit, {"A": True, "B": True}
    ).get_value("N2") is True


def test_invalid_fault_site_is_rejected():
    circuit = make_two_gate_circuit()

    with pytest.raises(SimulationError):
        FaultAwareCircuitSimulator.simulate(
            circuit,
            {"A": True, "B": True},
            [FaultDescriptor("UNKNOWN", "stuck_at", 0)],
        )
