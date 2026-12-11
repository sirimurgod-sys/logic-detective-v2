"""Import tester-log observations without coupling to the circuit simulator.

CSV schema:
  test_id,vector_json,outputs_json[,timestamp]
where vector_json and outputs_json are JSON objects, e.g.
  {"A":0,"B":1} and {"Y":1,"COUT":0}.
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Any, Iterable


@dataclass(frozen=True)
class TesterObservation:
    test_id: str
    vector: Mapping[str, int]
    outputs: Mapping[str, int]
    timestamp: str | None = None


class TesterLogError(ValueError):
    __test__ = False  # prevent pytest from treating this exception as a test class


def _bit_mapping(raw: str, field: str, row_number: int) -> dict[str, int]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TesterLogError(f"row {row_number}: invalid {field} JSON: {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise TesterLogError(f"row {row_number}: {field} must be a non-empty JSON object")
    result: dict[str, int] = {}
    for key, value in data.items():
        if value not in (0, 1, False, True):
            raise TesterLogError(f"row {row_number}: {field}[{key!r}] must be 0 or 1")
        result[str(key)] = int(value)
    return result


def load_tester_csv(path: str | Path) -> tuple[TesterObservation, ...]:
    observations: list[TesterObservation] = []
    with Path(path).open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"test_id", "vector_json", "outputs_json"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise TesterLogError(
                "CSV must contain columns: test_id, vector_json, outputs_json "
                "(timestamp is optional)"
            )
        for row_number, row in enumerate(reader, start=2):
            observations.append(TesterObservation(
                test_id=(row.get("test_id") or str(row_number)).strip(),
                vector=_bit_mapping(row.get("vector_json") or "", "vector_json", row_number),
                outputs=_bit_mapping(row.get("outputs_json") or "", "outputs_json", row_number),
                timestamp=(row.get("timestamp") or None),
            ))
    if not observations:
        raise TesterLogError("tester log contains no observations")
    return tuple(observations)


def to_afts_evidence(
    observations: Iterable[TesterObservation],
    *,
    vector_factory,
    output_factory=lambda outputs: outputs,
):
    """Convert imported records to AFTS `(vector, outputs)` evidence pairs.

    `vector_factory` adapts the project's TestVector constructor. Output mapping
    can normally be passed through unchanged.
    """
    return tuple(
        (vector_factory(dict(item.vector)), output_factory(dict(item.outputs)))
        for item in observations
    )
