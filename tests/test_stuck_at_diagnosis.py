
from circuitcheck.core import Circuit, Signal, Gate, GateType
from circuitcheck.simulation import TestVector
from circuitcheck.diagnosis.stuck_at import diagnose_stuck_at


def test_diagnosis_identifies_sa0_fault():
    golden = Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("Y")],
        gates=[
            Gate.create(GateType.AND, "Y", ["A", "B"]),
        ],
    )

    # Faulty circuit: Y is always 0 because A AND NOT A = 0.
    faulty = Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("Y")],
        gates=[
            Gate.create(GateType.NOT, "NA", ["A"]),
            Gate.create(GateType.AND, "Y", ["A", "NA"]),
        ],
    )

    vectors = [
        TestVector.from_mapping({"A": False, "B": False}),
        TestVector.from_mapping({"A": False, "B": True}),
        TestVector.from_mapping({"A": True, "B": False}),
        TestVector.from_mapping({"A": True, "B": True}),
    ]

    result = diagnose_stuck_at(golden, faulty, vectors)

    remaining_labels = {
        hypothesis.label for hypothesis in result.remaining_hypotheses
    }

    assert result.tested_vectors == 4
    assert "Y:SA0" in remaining_labels
