
"""Import tester-log observations without coupling to the circuit simulator.

CSV schema:
  test_id,vector_json,outputs_json[,timestamp]
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping


@dataclass(frozen=True)
class TesterObservation:
    test_id: str
    vector: Mapping[str, int]
    outputs: Mapping[str, int]
    timestamp: str | None = None


class TesterLogError(ValueError):
    __test__ = False


def _bit_mapping(raw: str, field: str, row_number: int) -> dict[str, int]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TesterLogError(
            f"row {row_number}: invalid {field} JSON: {exc}"
        ) from exc

    if not isinstance(data, dict) or not data:
        raise TesterLogError(
            f"row {row_number}: {field} must be a non-empty JSON object"
        )

    result: dict[str, int] = {}
    for key, value in data.items():
        if value not in (0, 1, False, True):
            raise TesterLogError(
                f"row {row_number}: {field}[{key!r}] must be 0 or 1"
            )
        result[str(key)] = int(value)

    return result


def _parse_tester_csv(handle) -> tuple[TesterObservation, ...]:
    observations: list[TesterObservation] = []
    reader = csv.DictReader(handle)

    required = {"test_id", "vector_json", "outputs_json"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise TesterLogError(
            "CSV must contain columns: test_id, vector_json, outputs_json "
            "(timestamp is optional)"
        )

    for row_number, row in enumerate(reader, start=2):
        observations.append(
            TesterObservation(
                test_id=(row.get("test_id") or str(row_number)).strip(),
                vector=_bit_mapping(
                    row.get("vector_json") or "", "vector_json", row_number
                ),
                outputs=_bit_mapping(
                    row.get("outputs_json") or "", "outputs_json", row_number
                ),
                timestamp=(row.get("timestamp") or None),
            )
        )

    if not observations:
        raise TesterLogError("tester log contains no observations")

    return tuple(observations)


def load_tester_csv(path: str | Path) -> tuple[TesterObservation, ...]:
    """Load tester observations from a CSV file."""
    with Path(path).open(
        "r", newline="", encoding="utf-8-sig"
    ) as handle:
        return _parse_tester_csv(handle)


def load_tester_csv_text(content: str) -> tuple[TesterObservation, ...]:
    """Load tester observations directly from CSV text."""
    if not isinstance(content, str) or not content.strip():
        raise TesterLogError("tester log is empty")

    return _parse_tester_csv(io.StringIO(content.lstrip("\ufeff")))


def to_afts_evidence(
    observations: Iterable[TesterObservation],
    *,
    vector_factory,
    output_factory=lambda outputs: outputs,
):
    """Convert records to AFTS (vector, outputs) evidence pairs."""
    return tuple(
        (
            vector_factory(dict(item.vector)),
            output_factory(dict(item.outputs)),
        )
        for item in observations
    )
