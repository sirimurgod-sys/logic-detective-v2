from pathlib import Path

import pytest

from circuitcheck import BenchParser, Signal
from circuitcheck.tracing import BacktraceError, Backtracer


SAMPLES = Path(__file__).parents[2] / "datasets" / "samples"


def load_sample(name: str):
    return BenchParser.parse_file(SAMPLES / name)


def test_half_adder_sum_trace_reaches_both_primary_inputs():
    circuit = load_sample("half_adder.bench")
    result = Backtracer(circuit).trace_output("SUM")

    assert result.target == Signal("SUM")
    assert [str(signal) for signal in result.primary_inputs] == ["A", "B"]
    assert [str(gate.output) for gate in result.gates] == ["SUM"]
    assert [str(signal) for signal in result.signals] == ["SUM", "A", "B"]


def test_half_adder_carry_trace_is_independent_of_sum_cone():
    result = Backtracer(load_sample("half_adder.bench")).trace_output("CARRY")
    assert [str(signal) for signal in result.primary_inputs] == ["A", "B"]
    assert [str(gate.output) for gate in result.gates] == ["CARRY"]


def test_full_adder_trace_follows_all_transitive_fanin():
    result = Backtracer(load_sample("full_adder.bench")).trace_output("COUT")
    assert {str(signal) for signal in result.primary_inputs} == {"A", "B", "CIN"}
    assert {str(gate.output) for gate in result.gates} == {
        "P", "G", "H", "COUT"
    }


def test_shared_fanin_signal_is_reported_once():
    circuit = BenchParser.parse_text("""
    INPUT(A)
    INPUT(B)
    OUTPUT(Y)
    N1 = AND(A, B)
    N2 = OR(A, B)
    Y = XOR(N1, N2)
    """)
    result = Backtracer(circuit).trace_output("Y")
    assert len(result.signals) == len(set(result.signals))
    assert [str(signal) for signal in result.primary_inputs] == ["A", "B"]
    assert len(result.gates) == 3


def test_trace_can_start_at_internal_signal():
    circuit = BenchParser.parse_text("""
    INPUT(A)
    INPUT(B)
    OUTPUT(Y)
    N1 = AND(A, B)
    Y = NOT(N1)
    """)
    result = Backtracer(circuit).trace_signal("N1")
    assert [str(signal) for signal in result.primary_inputs] == ["A", "B"]
    assert [str(gate.output) for gate in result.gates] == ["N1"]


def test_primary_input_target_is_a_terminal_trace():
    circuit = load_sample("half_adder.bench")
    result = Backtracer(circuit).trace_signal("A")
    assert result.signals == (Signal("A"),)
    assert result.primary_inputs == (Signal("A"),)
    assert result.gates == ()
    assert result.steps[0].is_primary_input


def test_non_output_rejected_by_trace_output():
    with pytest.raises(BacktraceError, match="not a declared primary output"):
        Backtracer(load_sample("half_adder.bench")).trace_output("A")


def test_unknown_signal_rejected():
    with pytest.raises(BacktraceError, match="Unknown signal"):
        Backtracer(load_sample("half_adder.bench")).trace_signal("MISSING")


def test_invalid_signal_type_rejected():
    with pytest.raises(TypeError, match="Signal or string"):
        Backtracer(load_sample("half_adder.bench")).trace_signal(42)  # type: ignore[arg-type]


def test_trace_steps_include_depth_and_parent_relationship():
    circuit = BenchParser.parse_text("""
    INPUT(A)
    INPUT(B)
    OUTPUT(Y)
    N1 = AND(A, B)
    Y = NOT(N1)
    """)
    result = Backtracer(circuit).trace_output("Y")
    by_name = {str(step.signal): step for step in result.steps}
    assert by_name["Y"].depth == 0
    assert by_name["N1"].depth == 1
    assert by_name["N1"].parent_signal == Signal("Y")
    assert by_name["A"].depth == 2
    assert by_name["A"].parent_signal == Signal("N1")
