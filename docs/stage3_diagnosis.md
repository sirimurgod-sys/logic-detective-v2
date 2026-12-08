# Stage 3 – Fault Diagnosis

## Scope

Stage 3 extends the existing Stage 1 circuit model, Stage 2 simulation/comparison,
and structural backtracer. It implements lightweight, explainable diagnosis for
**single-gate substitution hypotheses** among the supported BENCH gate types.
It does not implement industrial CPT, complete SCOAP, SAT-based DTPG, formal
fault diagnosis, sequential diagnosis, or multiple simultaneous fault solving.

## Workflow

**DETECT → TRACE / SUSPECT INTERSECTION → RANK → DISTINGUISH → ASSESS**

1. `compare_circuits()` supplies failing input vectors, mismatching primary
   outputs, expected outputs, and actual outputs.
2. `run_cpt()` structurally traces each mismatching primary output through its
   transitive fan-in cone. The union is the candidate pool; the intersection
   contains gates common to every failed test case's traced cone. If the
   intersection is empty, the diagnosis engine uses the union as a broader pool.
   This is structural backward tracing, not proof that every traced gate caused
   the mismatch.
3. `rank_gates()` calculates local controllability costs for forcing each gate
   output to 0 or 1 and a reverse-propagated observability cost to a primary
   output. Lower scores mean easier heuristic controllability/observability.
   This is SCOAP-inspired, not a complete implementation of SCOAP.
4. `generate_gate_substitution_hypotheses()` enumerates other supported gate
   types of compatible arity at candidate outputs.
5. `generate_distinguishing_vectors()` exhaustively examines the input space
   (bounded by `max_vectors`) and greedily selects vectors that separate pairs
   of hypothesis-predicted primary-output behaviours. It is a lightweight
   DTPG-inspired method, not SAT-based or industrial diagnostic ATPG. Pairs
   that cannot be separated within the enumerated space are reported unresolved.
6. `diagnose()` applies the original test vectors and selected distinguishing
   vectors to the faulty circuit, then retains hypotheses consistent with the
   observed primary outputs.
7. `render_diagnosis_report()` emits mismatch evidence, suspect rankings,
   distinguishing vectors, remaining alternatives, and optional repair evidence.

## API example

```python
from circuitcheck import BenchParser
from circuitcheck.simulation import generate_test_vectors
from circuitcheck.diagnosis import diagnose, render_diagnosis_report

reference = BenchParser.parse_file("datasets/samples/full_adder.bench")
# faulty is another Circuit with the same primary input/output names.
vectors = generate_test_vectors(reference)
result = diagnose(reference, faulty, vectors)
print(render_diagnosis_report(result))
print([hypothesis.label for hypothesis in result.remaining_hypotheses])
```

## Public modules

- `circuitcheck.diagnosis.cpt`: `run_cpt`, `intersect_suspects`
- `circuitcheck.diagnosis.hypotheses`: `FaultHypothesis`,
  `generate_gate_substitution_hypotheses`
- `circuitcheck.diagnosis.distinguishing_vectors`:
  `generate_distinguishing_vectors`
- `circuitcheck.diagnosis.ranking`: `rank_gates`
- `circuitcheck.diagnosis.engine`: `diagnose`
- `circuitcheck.diagnosis.report`: `diagnosis_report_data`,
  `render_diagnosis_report`

## Restricted repair

`circuitcheck.repair.attempt_repair()` tries single-gate, arity-compatible
substitutions at supplied suspect signals on the faulty circuit. A candidate
must match golden outputs on the supplied training vectors and on a separately
sampled set of unique input vectors excluded from the training set. The repair
is accepted only when exactly one candidate passes. If there are no unseen
input combinations, more than one candidate passes, or no candidate passes,
no repaired circuit is returned. This is sampled re-verification, not formal
combinational equivalence proof.

## Limitations and future work

- CPT currently uses the existing structural fan-in traversal and mismatch
  output seeds; it does not perform detailed value-sensitive path sensitisation.
- Suspect intersection is structural across failed test cases and may be empty;
  in that case the engine falls back to the union so plausible suspects are not
  discarded.
- Controllability/observability are simplified cost heuristics; they are not
  calibrated probabilities or full SCOAP values.
- Distinguishing-vector generation enumerates bounded binary input combinations.
- Hypotheses assume one substituted gate at a time. Multiple simultaneous
  faulty gates, sequential circuits, SAT/SMT, formal equivalence, and general
  RTL remain future extensions.
- A unique surviving hypothesis is evidence under the tested model and vectors,
  not mathematical proof that no other fault model exists.
