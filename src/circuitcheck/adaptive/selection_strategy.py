"""Deterministic minimax hypothesis-partition scoring."""
from collections import defaultdict
from dataclasses import dataclass
from typing import Hashable, Mapping


@dataclass(frozen=True, slots=True)
class PartitionScore:
    largest_partition: int
    separated_pairs: int
    estimated_cost: int


def score_partition(signatures: Mapping[str, Hashable], estimated_cost: int = 0) -> PartitionScore:
    """Score one vector: minimize worst-case survivors, then split more pairs."""
    groups: dict[Hashable, int] = defaultdict(int)
    for signature in signatures.values():
        groups[signature] += 1
    sizes = tuple(groups.values())
    pair_count = len(signatures) * (len(signatures) - 1) // 2
    within_pairs = sum(size * (size - 1) // 2 for size in sizes)
    return PartitionScore(max(sizes, default=0), pair_count - within_pairs, estimated_cost)
