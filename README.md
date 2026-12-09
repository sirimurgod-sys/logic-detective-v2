# The Logic Detective

**Give it a golden circuit and a broken copy. It tells you which gate is faulty, proposes the repair, and checks that the repair works.**

The Logic Detective (package name `circuitcheck`) is an automated verification, fault-diagnosis and repair pipeline for
combinational digital circuits in ISCAS `.bench` format. It was built stage by stage; this repository keeps each stage as
a tagged commit and joins them into one tool.

```
DETECT -> TRACE -> RANK -> DISTINGUISH -> DIAGNOSE -> REPAIR -> VERIFY
```

## Quick start (Windows 11, PowerShell)

```powershell
git clone <your-repo-url> logic-detective
cd logic-detective
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

logic-detective demo adder4                       # break a circuit at random and let the detective find it
logic-detective diagnose golden.bench broken.bench --html report.html
pytest                                            # all stage tests + end-to-end tests
```

Without installing, `python -m circuitcheck demo adder4` works from the repository root after `$env:PYTHONPATH="src"`.
Python 3.12 or newer is required; there are no runtime dependencies.

## What it does

```
logic-detective diagnose golden.bench broken.bench --html report.html --json result.json --repaired fixed.bench
```

```
VERDICT: FAULT LOCALISED
  location certainty: HIGH (one gate explains every observation; all other substitutions were contradicted; all 2^9 input combinations were observed)
  faulty gate: gate fa2_p: golden XOR, behaves like XNOR
  repair: replace fa2_p: XNOR -> XOR (in the faulty netlist)
  verification: holdout 128/128, exhaustive equivalence PROVED  -> VERIFIED
  cross-check vs netlist diff: agrees
```

`--html` writes a self-contained page with a circuit diagram (diagnosed gate in red, traced suspects in amber). A worked example is in
[`docs/example/`](docs/example/).

| Command | Purpose |
|---|---|
| `diagnose GOLDEN FAULTY` | Detect, locate, repair and verify. Options: `--report`, `--json`, `--html`, `--repaired`, `--seed`, `--exhaustive-max-inputs`, `--detection-vectors` |
| `demo [CIRCUIT]` | Inject a random (or `--gate G --to TYPE`) fault, run the detective blind, and score it |
| `inject GOLDEN -o OUT` | Write a faulty copy of a circuit |
| `campaign [CIRCUITS...]` | Score the detective over many injected faults (`--all-faults`, `--jobs N`) |
| `list` | Show the bundled benchmark circuits |

Anywhere a circuit is expected you can pass a file path or the name of a bundled benchmark (`adder4`, `c17`, ...).

Python API:

```python
from circuitcheck.pipeline import run_pipeline_files, render_summary
result = run_pipeline_files("golden.bench", "broken.bench")
print(result.verdict, result.fault_gates, result.repair_verified)
print(render_summary(result))
```

## How the stages fit together

| Stage | Package | What it contributes | Tests | Git tag |
|---|---|---|---|---|
| 1 | `core`, `parser` | Immutable circuit model, strict BENCH parser (and a writer) | `tests/stage1_core_parser` | `stage1` |
| 2 | `simulation` | Gate logic, simulator, exhaustive / corner / walking / random vectors | `tests/stage2_simulation` | `stage2` |
| 3 | `simulation`, `tracing`, `diagnosis` | Golden-vs-faulty comparison, backward tracing, suspect ranking, hypotheses, distinguishing vectors | `tests/stage3_diagnosis` | `stage3` |
| 4 | `repair` | Restricted single-gate repair, re-verified on fresh vectors | `tests/stage4_repair` | `stage4` |
| 5 | `verification` | Independent holdout verification of the repair | `tests/stage5_verification` | `stage5` |
| integration | `pipeline`, `faults`, `campaign`, `cli` | One run from two files to a verified answer | `tests/integration` | `v1.0.0` |

The integration layer decides **which vectors go where**, because that is where the stages can quietly contaminate each other:

* Circuits with at most 10 inputs are tested on **every** input combination, which makes detection complete and lets the final check be a proof of equivalence.
* Larger circuits use corner and walking patterns plus seeded random vectors, escalating the budget while nothing mismatches. This is sampling, not proof.
* Stage 4's training vectors, Stage 4's own fresh vectors and the Stage 5 holdout are kept **disjoint**; a test asserts it.

## Results

Fault-injection campaign: every fault is a single gate whose type is replaced, injected into one of ten benchmark circuits (up to 33 inputs and 97 gates), then diagnosed with no knowledge of which gate was changed.
Full table: [`docs/campaign_results.md`](docs/campaign_results.md). Reproduce with `logic-detective campaign --max-faults 80 --seed 2026`.

| | Count | Share of detected faults |
|---|---:|---:|
| Faults injected | 555 | |
| Never visible in the outputs (nothing to find) | 15 | |
| **Detected** | **540** | |
| Exact: one gate, one replacement type | 454 | 84.1% |
| Right gate, several replacement types fit | 47 | 8.7% |
| Several gates fit equally well | 39 | 7.2% |
| Repair accepted **and** independently verified | 445 | 82.4% |
| Wrong gate reported | 0 | 0% |

How to read these numbers honestly:

* **"Wrong gate: 0" is close to true by construction.** Every injected fault is inside the tool's own fault model, and with exhaustive evidence the true fault can never be ruled out. That row checks the wiring between stages; it says nothing about real-world faults. The meaningful figures are the exact rate (84%) and the repair rate (82%).
* 10 of the 15 invisible faults are proven functionally equivalent by exhaustive simulation. The other 5, on the 17- and 33-input adders, are `OR -> XOR` on carry gates, the same pattern: a carry's generate and propagate terms are never both 1, so the circuit computes the same function. They are not individually proven, because 2^33 vectors cannot be enumerated.
* The 16% that is not exact is mostly genuinely unresolvable from outputs alone. Flipping any one of the 7 XORs in a parity tree gives the same circuit function, so the detective reports all 7 and refuses to pick.
* Only `c17` is a real ISCAS-85 circuit. The other nine are generated by [`datasets/generate_benchmarks.py`](datasets/generate_benchmarks.py) and their functions are verified against Python arithmetic in `tests/integration/test_benchmarks.py`. There are no results yet on the larger ISCAS circuits (c432 and up).

## Limitations - read these before demoing

1. **It needs a golden reference.** This is differential debugging: it compares a faulty netlist with a known-good one that declares the same `INPUT`/`OUTPUT` names. It cannot find a fault in a circuit it has nothing to compare against.
2. **The fault model is one gate with its type replaced** (for example NAND -> NOR) by another of compatible input count. Stuck-at faults, rewired inputs, missing or extra gates and two simultaneous faults are not in the model. The tool detects these as **`OUT_OF_MODEL`** and says so; it does not guess.
3. **Sampled mode can miss rare faults, and then reports a clean result.** In a 16-bit equality checker, a fault that only shows when `A == ~B` is a 1-in-65,000 event; in 3 of 4 seeds the tool found no mismatch. The headline then reads *"NO FAULT FOUND in N sampled vectors - equivalence NOT proven"*. A regression test (`test_known_blind_spot_...`) pins this behaviour. Only circuits with at most 10 inputs get a proof.
4. **Outputs may not pin the gate down.** Reconvergent or redundant logic makes some gates indistinguishable; the verdict is then `FAULT_AMBIGUOUS` with all candidates listed, and no repair is applied.
5. **Combinational circuits only.** Sequential elements (`DFF`) are not supported.
6. **Location and repair are separate claims.** A circuit can have its faulty gate found but not repaired (for example, two replacement types fit equally well). Tiny circuits are hardest: with 8 input combinations there is little room to train, verify and hold out.
7. **Speed.** The simulator is pure Python: about a second for a 97-gate circuit, and a campaign over ten benchmarks takes about 2 minutes. Circuits with thousands of gates need a faster simulator.

## Repository layout

```
src/circuitcheck/
  core/ parser/            Stage 1  circuit model, BENCH parser and writer
  simulation/              Stage 2-3  gates, simulator, vectors, comparison
  tracing/ diagnosis/      Stage 3  backtracing, ranking, hypotheses, distinguishing vectors
  repair/                  Stage 4  restricted repair
  verification/            Stage 5  holdout verification
  pipeline/                integration  runner, config, vectors, reports (text, Markdown, JSON, HTML)
  faults.py campaign.py    fault injection and scoring
  cli.py                   the logic-detective command
datasets/
  samples/                 the two original sample circuits
  benchmarks/              ten benchmark circuits + generator
docs/                      stage design notes, campaign results, worked example
tests/
  stage1_core_parser/ stage2_simulation/ stage3_diagnosis/ stage4_repair/ stage5_verification/
  integration/             end-to-end, CLI, benchmarks, fault injection, campaign
```

## Tests

```powershell
pytest                              # everything (about 45 s)
pytest tests/stage3_diagnosis       # one stage
pytest tests/integration            # the integrated pipeline only
```

## Changes made to the stage code while integrating

The stage packages are used as they were, apart from three deliberate changes, each covered by tests:

* `distinguishing_vectors.py` - selection now uses partition refinement instead of rescoring every pair, applies each hypothesis once, and accepts a `candidate_vectors` pool so circuits too wide to enumerate can be handled. Checked against a brute-force oracle (`tests/stage3_diagnosis/test_distinguishing_vectors_oracle.py`).
* `diagnosis/engine.py` - a new opt-in `prefilter=True` path rejects hypotheses at their first contradiction and distinguishes only among survivors. It returns the same `remaining_hypotheses` as the default path (`tests/stage3_diagnosis/test_prefilter_equivalence.py`); the default behaviour is unchanged. This cut a 97-gate diagnosis from 7.5 s to 1.3 s.
* `parser/` - added `bench_writer.py` (round-trip tested).
