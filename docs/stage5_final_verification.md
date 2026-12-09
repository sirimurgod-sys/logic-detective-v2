# Stage 5 – Independent Final Verification

## Purpose

Stage 5 adds a final verification layer after Stage 4 has accepted a restricted
repair. It does not assume that Stage 4's decision is sufficient: it independently
compares the repaired circuit against the golden/reference circuit on a separate
holdout set.

## Workflow

1. Receive the golden/reference circuit and the Stage 4 `RepairResult`.
2. Require Stage 4 to have accepted exactly one candidate and supplied a repaired
   circuit.
3. Receive a non-empty set of complete, unique primary-input assignments.
4. Reject any final holdout vector that overlaps Stage 4's training or fresh
   verification vectors.
5. Simulate the golden and repaired circuits on identical holdout vectors.
6. Compare every declared primary output.
7. Return PASS only if every final holdout vector matches; otherwise return FAIL
   with per-vector mismatch evidence.
8. Render a Markdown report with counts and mismatch details.

## Public API

```python
from circuitcheck.verification import (
    verify_repaired_circuit,
    render_final_verification_report,
)

result = verify_repaired_circuit(
    reference_circuit,
    repair_result,
    independent_holdout_vectors,
)
print(render_final_verification_report(result))
```

`FinalVerificationResult` exposes `passed`, `vectors`, `comparison`, `reason`,
`checked_count`, `passed_count`, and `failed_count`.

## Safety and acceptance rules

- Stage 5 refuses a Stage 4 result that was not accepted or has no repaired
  circuit.
- At least one final holdout vector is required.
- Every vector must assign every primary input exactly once.
- Duplicate vectors are rejected.
- Vectors already used by Stage 4's training or fresh verification are rejected.
- The final comparison is read-only; neither reference nor repaired circuit is
  modified.
- Any output mismatch causes a FAIL result.

## Limitations

This is independent sampled verification, not formal equivalence proof. For a
small combinational circuit, exhaustive verification across every possible input
combination gives stronger coverage, provided the vectors are reserved and not
reused for training or earlier verification. SAT-based equivalence and sequential
circuit verification remain outside the current project scope.
