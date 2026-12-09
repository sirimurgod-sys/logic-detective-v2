# The Logic Detective - Run Report

**Verdict:** FAULT LOCALISED  
**Golden:** `adder4.bench` | **Faulty:** `adder4_faulty`  
**Mode:** exhaustive (9 inputs) | **Seed:** 2026

## Fault location

- gate fa2_p: golden XOR, behaves like XNOR

Location certainty: **HIGH** (one gate explains every observation; all other substitutions were contradicted; all 2^9 input combinations were observed)

## Repair

- Replace fa2_p: XNOR -> XOR in the faulty netlist.
- Independently verified: **yes**

## Vectors used

| Purpose | Vectors |
|---|---:|
| Detection (Stage 2) | 512 |
| Repair training (Stage 4) | 128 |
| Repair fresh re-verification (Stage 4) | 256 |
| Independent holdout (Stage 5) | 128 |

## Pipeline stages

| Stage | Step | Status | Time (s) | Detail |
|---|---|---|---:|---|
| Stage 1 | Load and validate circuits | ok | 0.00 | 9 inputs, 5 outputs; golden 25 gates, faulty 25 gates |
| Stage 2 | Generate vectors, simulate and compare | ok | 0.05 | exhaustive: 512 vectors, 512 failing |
| Stage 3 | Trace, rank, distinguish and diagnose | ok | 0.16 | 21 traced gates, 11 ranked suspects, 52 hypotheses, 1 consistent |
| Stage 4 | Restricted repair | ok | 0.06 | accepted: Exactly one candidate passed training and fresh-vector re-verification. |
| Stage 5 | Independent final verification | ok | 0.04 | holdout 128/128 pass; exhaustive equivalence proved |

## Stage 3 diagnosis detail

### The Logic Detective – Diagnosis Report

**Status:** single_hypothesis_remains
**Evidence confidence:** Medium – A small candidate set remains, but alternatives or model limitations prevent a stronger conclusion.
**Passing cases:** 0
**Failing cases:** 512

#### Suspect ranking

| Rank | Gate output | Type | CC0 | CC1 | CO | Score |
|---:|---|---|---:|---:|---:|---:|
| 1 | fa0_p | XOR | 3.0 | 3.0 | 3.0 | 6.0 |
| 2 | S2 | BUF | 9.0 | 9.0 | 0.0 | 9.0 |
| 3 | fa0_c | OR | 5.0 | 4.0 | 5.0 | 9.0 |
| 4 | fa1_c | OR | 7.0 | 4.0 | 5.0 | 9.0 |
| 5 | fa1_p | XOR | 3.0 | 3.0 | 6.0 | 9.0 |
| 6 | fa2_p | XOR | 3.0 | 3.0 | 6.0 | 9.0 |
| 7 | fa2_s | XOR | 8.0 | 8.0 | 1.0 | 9.0 |
| 8 | fa0_g | AND | 2.0 | 3.0 | 8.0 | 10.0 |
| 9 | fa0_h | AND | 2.0 | 5.0 | 8.0 | 10.0 |
| 10 | fa1_g | AND | 2.0 | 3.0 | 10.0 | 12.0 |
| 11 | fa1_h | AND | 4.0 | 8.0 | 8.0 | 12.0 |

#### Why gates were suspected

- **S2 (BUF)** appears in 512 failing trace(s)
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': False, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': False, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': True, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': True, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': False, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': False, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': True, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': True, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': False, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': False, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': True, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': True, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': False, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': False, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': True, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': True, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': False, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': False, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': True, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': True, 'CIN': True}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': True, 'B3': False, 'CIN': False}`; mismatching outputs: S2
  - Vector `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': True, 'B3': False, 'CIN': True}`; mismatching outputs: S2
- ... 7167 more line(s) omitted
#### Remaining fault hypotheses

- fa2_p: XOR->XNOR

#### Mismatch evidence

- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': False, 'CIN': False}`: expected `{'S0': False, 'S1': False, 'S2': False, 'S3': False, 'COUT': False}`, actual `{'S0': False, 'S1': False, 'S2': True, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': False, 'CIN': True}`: expected `{'S0': True, 'S1': False, 'S2': False, 'S3': False, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': True, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': True, 'CIN': False}`: expected `{'S0': False, 'S1': False, 'S2': False, 'S3': True, 'COUT': False}`, actual `{'S0': False, 'S1': False, 'S2': True, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': False, 'B3': True, 'CIN': True}`: expected `{'S0': True, 'S1': False, 'S2': False, 'S3': True, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': True, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': False, 'CIN': False}`: expected `{'S0': False, 'S1': False, 'S2': True, 'S3': False, 'COUT': False}`, actual `{'S0': False, 'S1': False, 'S2': False, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': False, 'CIN': True}`: expected `{'S0': True, 'S1': False, 'S2': True, 'S3': False, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': False, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': True, 'CIN': False}`: expected `{'S0': False, 'S1': False, 'S2': True, 'S3': True, 'COUT': False}`, actual `{'S0': False, 'S1': False, 'S2': False, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': False, 'B2': True, 'B3': True, 'CIN': True}`: expected `{'S0': True, 'S1': False, 'S2': True, 'S3': True, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': False, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': False, 'CIN': False}`: expected `{'S0': False, 'S1': True, 'S2': False, 'S3': False, 'COUT': False}`, actual `{'S0': False, 'S1': True, 'S2': True, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': False, 'CIN': True}`: expected `{'S0': True, 'S1': True, 'S2': False, 'S3': False, 'COUT': False}`, actual `{'S0': True, 'S1': True, 'S2': True, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': True, 'CIN': False}`: expected `{'S0': False, 'S1': True, 'S2': False, 'S3': True, 'COUT': False}`, actual `{'S0': False, 'S1': True, 'S2': True, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': False, 'B3': True, 'CIN': True}`: expected `{'S0': True, 'S1': True, 'S2': False, 'S3': True, 'COUT': False}`, actual `{'S0': True, 'S1': True, 'S2': True, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': False, 'CIN': False}`: expected `{'S0': False, 'S1': True, 'S2': True, 'S3': False, 'COUT': False}`, actual `{'S0': False, 'S1': True, 'S2': False, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': False, 'CIN': True}`: expected `{'S0': True, 'S1': True, 'S2': True, 'S3': False, 'COUT': False}`, actual `{'S0': True, 'S1': True, 'S2': False, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': True, 'CIN': False}`: expected `{'S0': False, 'S1': True, 'S2': True, 'S3': True, 'COUT': False}`, actual `{'S0': False, 'S1': True, 'S2': False, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': False, 'B1': True, 'B2': True, 'B3': True, 'CIN': True}`: expected `{'S0': True, 'S1': True, 'S2': True, 'S3': True, 'COUT': False}`, actual `{'S0': True, 'S1': True, 'S2': False, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': False, 'CIN': False}`: expected `{'S0': True, 'S1': False, 'S2': False, 'S3': False, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': True, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': False, 'CIN': True}`: expected `{'S0': False, 'S1': True, 'S2': False, 'S3': False, 'COUT': False}`, actual `{'S0': False, 'S1': True, 'S2': True, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': True, 'CIN': False}`: expected `{'S0': True, 'S1': False, 'S2': False, 'S3': True, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': True, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': False, 'B3': True, 'CIN': True}`: expected `{'S0': False, 'S1': True, 'S2': False, 'S3': True, 'COUT': False}`, actual `{'S0': False, 'S1': True, 'S2': True, 'S3': True, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': True, 'B3': False, 'CIN': False}`: expected `{'S0': True, 'S1': False, 'S2': True, 'S3': False, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': False, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': True, 'B3': False, 'CIN': True}`: expected `{'S0': False, 'S1': True, 'S2': True, 'S3': False, 'COUT': False}`, actual `{'S0': False, 'S1': True, 'S2': False, 'S3': False, 'COUT': False}`; mismatches: S2
- Input `{'A0': False, 'A1': False, 'A2': False, 'A3': False, 'B0': True, 'B1': False, 'B2': True, 'B3': True, 'CIN': False}`: expected `{'S0': True, 'S1': False, 'S2': True, 'S3': True, 'COUT': False}`, actual `{'S0': True, 'S1': False, 'S2': False, 'S3': True, 'COUT': False}`; mismatches: S2
- ... 490 more line(s) omitted
#### Distinguishing vectors

- No separating vector was found or fewer than two hypotheses were available.

#### Repair and fresh-vector re-verification

- Accepted: True
- Result: Exactly one candidate passed training and fresh-vector re-verification.
- Ranked suspects considered: fa2_p
- Baseline failing cases: 128
- Fresh verification cases: 256
- Fresh verification failures: 0
- fa2_p: XNOR->AND: fresh verification passed=False (0 passed, 0 failed)
- fa2_p: XNOR->NAND: fresh verification passed=False (0 passed, 0 failed)
- fa2_p: XNOR->OR: fresh verification passed=False (0 passed, 0 failed)
- fa2_p: XNOR->NOR: fresh verification passed=False (0 passed, 0 failed)
- fa2_p: XNOR->XOR: fresh verification passed=True (256 passed, 0 failed)

> Evidence-based candidate status, not a calibrated probability. A single remaining hypothesis is not formal proof.

## Stage 5 final verification detail

### CircuitCheck – Stage 5 Final Verification

**Status:** PASS
**Vectors checked:** 128
**Vectors passed:** 128
**Vectors failed:** 0

Repaired circuit matched the golden circuit on every independent final verification vector.

#### Per-vector evidence
- Vector 1: `A0=0, A1=0, A2=0, A3=0, B0=0, B1=0, B2=0, B3=0, CIN=1` — PASS; mismatching outputs: None
- Vector 2: `A0=0, A1=0, A2=0, A3=0, B0=0, B1=0, B2=0, B3=1, CIN=1` — PASS; mismatching outputs: None
- Vector 3: `A0=0, A1=0, A2=0, A3=0, B0=0, B1=0, B2=1, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 4: `A0=0, A1=0, A2=0, A3=0, B0=0, B1=0, B2=1, B3=0, CIN=1` — PASS; mismatching outputs: None
- Vector 5: `A0=0, A1=0, A2=0, A3=0, B0=0, B1=1, B2=0, B3=1, CIN=0` — PASS; mismatching outputs: None
- Vector 6: `A0=0, A1=0, A2=0, A3=0, B0=0, B1=1, B2=1, B3=0, CIN=1` — PASS; mismatching outputs: None
- Vector 7: `A0=0, A1=0, A2=0, A3=0, B0=1, B1=0, B2=0, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 8: `A0=0, A1=0, A2=0, A3=0, B0=1, B1=0, B2=0, B3=0, CIN=1` — PASS; mismatching outputs: None
- Vector 9: `A0=0, A1=0, A2=0, A3=0, B0=1, B1=0, B2=1, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 10: `A0=0, A1=0, A2=0, A3=0, B0=1, B1=0, B2=1, B3=1, CIN=1` — PASS; mismatching outputs: None
- Vector 11: `A0=0, A1=0, A2=0, A3=0, B0=1, B1=1, B2=0, B3=1, CIN=0` — PASS; mismatching outputs: None
- Vector 12: `A0=0, A1=0, A2=0, A3=1, B0=0, B1=0, B2=0, B3=0, CIN=1` — PASS; mismatching outputs: None
- Vector 13: `A0=0, A1=0, A2=0, A3=1, B0=0, B1=1, B2=0, B3=1, CIN=1` — PASS; mismatching outputs: None
- Vector 14: `A0=0, A1=0, A2=0, A3=1, B0=1, B1=0, B2=0, B3=0, CIN=1` — PASS; mismatching outputs: None
- Vector 15: `A0=0, A1=0, A2=0, A3=1, B0=1, B1=0, B2=1, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 16: `A0=0, A1=0, A2=0, A3=1, B0=1, B1=1, B2=0, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 17: `A0=0, A1=0, A2=0, A3=1, B0=1, B1=1, B2=0, B3=1, CIN=1` — PASS; mismatching outputs: None
- Vector 18: `A0=0, A1=0, A2=0, A3=1, B0=1, B1=1, B2=1, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 19: `A0=0, A1=0, A2=0, A3=1, B0=1, B1=1, B2=1, B3=1, CIN=0` — PASS; mismatching outputs: None
- Vector 20: `A0=0, A1=0, A2=1, A3=0, B0=0, B1=0, B2=1, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 21: `A0=0, A1=0, A2=1, A3=0, B0=0, B1=0, B2=1, B3=1, CIN=1` — PASS; mismatching outputs: None
- Vector 22: `A0=0, A1=0, A2=1, A3=0, B0=0, B1=1, B2=0, B3=0, CIN=0` — PASS; mismatching outputs: None
- Vector 23: `A0=0, A1=0, A2=1, A3=0, B0=0, B1=1, B2=0, B3=1, CIN=1` — PASS; mismatching outputs: None
- Vector 24: `A0=0, A1=0, A2=1, A3=0, B0=0, B1=1, B2=1, B3=0, CIN=0` — PASS; mismatching outputs: None
- ... 106 more line(s) omitted
