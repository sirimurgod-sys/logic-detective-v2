import pytest

from circuitcheck.core import Circuit, Gate, GateType, Signal
from circuitcheck.innovation.gate_pin_faults import (
    GatePinFault,
    GatePinFaultHypothesis,
    generate_gate_pin_fault_hypotheses,
    simulate_gate_pin_faults,
)
from circuitcheck.innovation.tester_log import TesterObservation
from circuitcheck.diagnosis.single_gate_multi_fault import (
    diagnose_single_gate_multi_fault,
)
from circuitcheck.adaptive.gate_pin_fault_afts import (
    recommend_next_gate_pin_fault_test,
)
from circuitcheck.simulation import TestVector


def and2():
    return Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("Y")],
        gates=[Gate.create(GateType.AND, "Y", ["A", "B"])],
    )


def obs(a, b, y, test_id="T"):
    return TesterObservation(
        test_id=test_id,
        vector={"A": a, "B": b},
        outputs={"Y": y},
    )


def test_generation_includes_single_and_double_pin_faults():
    hs = generate_gate_pin_fault_hypotheses(and2(), "Y", max_simultaneous_faults=2)
    assert len(hs) == 8
    assert any(len(h.faults) == 1 for h in hs)
    assert any(len(h.faults) == 2 for h in hs)
    assert all(len({f.pin_index for f in h.faults}) == len(h.faults) for h in hs)


def test_double_sa1_fault_is_identified_from_complete_truth_table():
    # Both AND input pins are stuck at 1, so output is constantly 1.
    records = [
        obs(0, 0, 1, "T1"), obs(0, 1, 1, "T2"),
        obs(1, 0, 1, "T3"), obs(1, 1, 1, "T4"),
    ]
    result = diagnose_single_gate_multi_fault(
        and2(), records, "Y", max_simultaneous_faults=2
    )
    assert result.status == "UNIQUE_WITHIN_MODEL"
    assert len(result.remaining_hypotheses) == 1
    assert {f.label for f in result.remaining_hypotheses[0].faults} == {
        "Y[pin0]:SA1", "Y[pin1]:SA1"
    }


def test_masked_equivalent_faults_are_reported_as_ambiguous():
    # A stuck-low on either AND input forces Y low; the two explanations
    # cannot be distinguished from any primary-input vector.
    records = [
        obs(0, 0, 0, "T1"), obs(0, 1, 0, "T2"),
        obs(1, 0, 0, "T3"), obs(1, 1, 0, "T4"),
    ]
    result = diagnose_single_gate_multi_fault(
        and2(), records, "Y", max_simultaneous_faults=2
    )
    assert result.status == "AMBIGUOUS"
    assert len(result.remaining_hypotheses) > 1


def test_no_observations_rejected():
    with pytest.raises(ValueError, match="At least one"):
        diagnose_single_gate_multi_fault(and2(), [], "Y")


def test_unknown_gate_rejected():
    with pytest.raises(ValueError, match="No gate drives"):
        generate_gate_pin_fault_hypotheses(and2(), "MISSING")


def test_fault_count_cannot_exceed_gate_fanin():
    with pytest.raises(ValueError, match="exceeds"):
        generate_gate_pin_fault_hypotheses(and2(), "Y", max_simultaneous_faults=3)


@pytest.mark.parametrize("value", [2, -1, True, "0"])
def test_invalid_fault_value_rejected(value):
    with pytest.raises(ValueError):
        GatePinFault("Y", 0, value)


@pytest.mark.parametrize("pin", [-1, True, 1.5])
def test_invalid_pin_index_rejected(pin):
    with pytest.raises(ValueError):
        GatePinFault("Y", pin, 0)


def test_duplicate_pin_fault_in_hypothesis_rejected():
    with pytest.raises(ValueError, match="same gate pin"):
        GatePinFaultHypothesis(
            "bad", "Y", (GatePinFault("Y", 0, 0), GatePinFault("Y", 0, 1))
        )


def test_fault_on_pin_does_not_force_shared_source_net():
    # A also feeds Z. A fault on Y's pin 0 must not alter Z's observation.
    circuit = Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("Y"), Signal("Z")],
        gates=[
            Gate.create(GateType.AND, "Y", ["A", "B"]),
            Gate.create(GateType.BUF, "Z", ["A"]),
        ],
    )
    result = simulate_gate_pin_faults(
        circuit, {"A": True, "B": True}, [GatePinFault("Y", 0, 0)]
    )
    assert result.output_values[Signal("Y")] is False
    assert result.output_values[Signal("Z")] is True


def test_invalid_target_pin_rejected_by_simulator():
    with pytest.raises(ValueError, match="outside gate"):
        simulate_gate_pin_faults(
            and2(), {"A": True, "B": True}, [GatePinFault("Y", 2, 0)]
        )


def test_fault_hypothesis_cannot_span_two_gates():
    circuit = Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("Y"), Signal("Z")],
        gates=[
            Gate.create(GateType.AND, "Y", ["A", "B"]),
            Gate.create(GateType.OR, "Z", ["A", "B"]),
        ],
    )
    with pytest.raises(ValueError, match="one gate"):
        simulate_gate_pin_faults(
            circuit, {"A": True, "B": False},
            [GatePinFault("Y", 0, 0), GatePinFault("Z", 0, 1)]
        )


def test_observation_signal_mismatch_rejected():
    bad = TesterObservation("T1", {"A": 0}, {"Y": 0})
    with pytest.raises(ValueError, match="input mismatch"):
        diagnose_single_gate_multi_fault(and2(), [bad], "Y")


def test_afts_recommends_a_vector_for_multiple_survivors():
    hs = generate_gate_pin_fault_hypotheses(and2(), "Y", max_simultaneous_faults=2)
    # Select two hypotheses known to be distinguishable by at least one vector.
    chosen = (hs[0], hs[1])
    rec = recommend_next_gate_pin_fault_test(and2(), chosen)
    assert rec.status == "RECOMMENDED"
    assert rec.recommended_vector is not None
    assert rec.prediction_simulations > 0


def test_afts_unique_and_empty_statuses():
    empty = recommend_next_gate_pin_fault_test(and2(), [])
    assert empty.status == "NO_VALID_HYPOTHESES"
    hs = generate_gate_pin_fault_hypotheses(and2(), "Y", max_simultaneous_faults=1)
    unique = recommend_next_gate_pin_fault_test(and2(), [hs[0]])
    assert unique.status == "UNIQUE"


def test_afts_excludes_previously_tested_vectors():
    hs = generate_gate_pin_fault_hypotheses(and2(), "Y", max_simultaneous_faults=1)
    tested = [TestVector.from_mapping({"A": False, "B": False})]
    rec = recommend_next_gate_pin_fault_test(and2(), hs[:2], tested)
    if rec.recommended_vector is not None:
        assert rec.recommended_vector.as_dict() != tested[0].as_dict()


def test_afts_budget_exhaustion_does_not_return_partial_best():
    hs = generate_gate_pin_fault_hypotheses(and2(), "Y", max_simultaneous_faults=1)
    rec = recommend_next_gate_pin_fault_test(
        and2(), hs[:2], max_prediction_simulations=1
    )
    assert rec.status == "BUDGET_EXHAUSTED"
    assert rec.recommended_vector is None


def test_afts_reports_pool_exhaustion():
    hs = generate_gate_pin_fault_hypotheses(and2(), "Y", max_simultaneous_faults=1)
    all_vectors = [
        TestVector.from_mapping({"A": False, "B": False}),
        TestVector.from_mapping({"A": False, "B": True}),
        TestVector.from_mapping({"A": True, "B": False}),
        TestVector.from_mapping({"A": True, "B": True}),
    ]
    rec = recommend_next_gate_pin_fault_test(
        and2(), hs[:2], previously_tested_vectors=all_vectors
    )
    assert rec.status in {"AMBIGUOUS", "POOL_EXHAUSTED"}
    assert rec.recommended_vector is None
