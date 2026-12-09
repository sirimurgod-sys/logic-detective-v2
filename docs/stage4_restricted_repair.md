# Stage 4 – Restricted Automatic Repair

## Scope

Stage 4 adds a diagnosis-driven repair workflow over the Stage 3 suspect ranking.
It remains limited to one arity-compatible gate substitution at a time among the
nine supported BENCH gate types. It does not perform unrestricted rewrites,
multiple simultaneous gate repair, SAT-based equivalence, or sequential repair.

## Workflow

1. Receive the golden/reference circuit, faulty circuit, Stage 3 diagnosis result,
   and training vectors.
2. Use Stage 3 ranked suspect gates as the repair candidate locations.
3. Enumerate supported replacement gate types with compatible arity.
4. Apply each hypothesis to an independent copy of the faulty circuit. Neither
   the golden circuit nor the supplied faulty circuit is modified.
5. Compare each candidate with the golden circuit on the training vectors.
6. For candidates that pass training, generate unique fresh vectors that are
   excluded from the training set and compare again.
7. Accept only if exactly one candidate passes both phases. Reject no-match,
   no-fresh-vector, and ambiguous outcomes.
8. Return candidate-by-candidate evidence, the baseline comparison, the fresh
   verification vectors, and the accepted candidate's fresh comparison.

## Public API

```python
from circuitcheck.repair import repair_from_diagnosis

repair = repair_from_diagnosis(
    reference_circuit,
    faulty_circuit,
    diagnosis_result,
    training_vectors,
    fresh_vector_count=32,
    seed=2026,
)

if repair.accepted:
    repaired_circuit = repair.repaired_circuit
```

The lower-level `attempt_repair()` remains available when a caller explicitly
supplies suspect signal names. `repair_from_diagnosis()` is the preferred Stage 4
entry point because it uses the Stage 3 ranking.

## Safety and acceptance rules

- At least one training vector is required.
- The supplied faulty circuit must fail at least one training vector; otherwise
  repair is refused.
- Candidate gate substitutions must preserve the driven output and satisfy the
  existing circuit model's arity and connectivity validation.
- Candidates are evaluated on copies; the input circuits are preserved.
- A candidate must match golden outputs on every training vector and every fresh
  verification vector.
- Exactly one passing candidate is required. Multiple passing candidates are
  considered ambiguous and no repair is applied.
- If the training set leaves no fresh input combinations, sampled repair is
  refused rather than claiming independent verification.
- Fresh vectors are deterministic when a fixed seed is supplied.

## Evidence

`RepairResult` records:
- whether repair was accepted and the reason;
- ranked suspect signal names considered;
- baseline failing-case count;
- each candidate's training and fresh-verification outcome;
- the training vectors and fresh verification vectors; and
- the accepted candidate's fresh comparison result.

The diagnosis Markdown report can include this repair evidence.

## Limitations

Fresh-vector verification is sampling, not formal equivalence proof. The
supported fault model is a single-gate substitution. Equivalent gate aliases
such as BUF and BUFF may produce multiple passing candidates; the system rejects
such ambiguous repairs instead of choosing arbitrarily. Unsupported faults,
multiple simultaneous faults, sequential circuits, and structural redesign
remain outside Stage 4.
