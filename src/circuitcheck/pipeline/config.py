"""Tunable settings for one Logic Detective run."""

from dataclasses import dataclass


def _positive_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class PipelineConfig:
    """Vector budgets and the random seed. The defaults suit circuits up to ~100 gates.

    ``exhaustive_max_inputs``: circuits with at most this many inputs are tested on
    *every* input combination, which makes detection and the final equivalence
    check complete. Larger circuits use sampled vectors, which can miss faults
    that are rarely exercised.
    """

    seed: int = 2026
    exhaustive_max_inputs: int = 10
    detection_vectors: int = 512
    max_detection_vectors: int = 8192
    distinguishing_pool: int = 128
    fresh_vectors: int = 128
    holdout_vectors: int = 256
    max_evidence_vectors: int = 128

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed must be an integer")
        for name in (
            "exhaustive_max_inputs", "detection_vectors", "max_detection_vectors",
            "distinguishing_pool", "fresh_vectors", "holdout_vectors",
            "max_evidence_vectors",
        ):
            _positive_int(name, getattr(self, name))
        if self.max_detection_vectors < self.detection_vectors:
            raise ValueError("max_detection_vectors must be at least detection_vectors")
        if self.exhaustive_max_inputs > 20:
            raise ValueError("exhaustive_max_inputs above 20 would need over a million vectors")
