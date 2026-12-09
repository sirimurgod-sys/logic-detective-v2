from pathlib import Path

import pytest

from circuitcheck import BenchParser

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "datasets" / "benchmarks"


@pytest.fixture(scope="session")
def load():
    cache = {}

    def _load(name: str):
        if name not in cache:
            cache[name] = BenchParser.parse_file(BENCH / f"{name}.bench")
        return cache[name]

    return _load
