# CircuitCheck – Stage 1

**Automated Digital Circuit Verification, Diagnosis and Restricted Repair System**

Stage 1 delivers the foundational Python data model, strict BENCH parser, circuit
validation, structural indexes, topological ordering, sample circuits, and pytest
tests. It intentionally does **not** implement simulation, test-vector generation,
fault diagnosis, repair, or a GUI.

The eventual methodology is:

**DETECT → TRACE → RANK → DISTINGUISH → DIAGNOSE → REPAIR → VERIFY**

## Requirements

- Windows 11 (64-bit)
- Python 3.12 or newer
- PowerShell
- Git (optional, for repository management)

No third-party runtime dependency is required. `pytest` is used for development tests.

## Repository layout

```text
CircuitCheck/
├── README.md
├── pyproject.toml
├── requirements.txt
├── .gitignore
├── src/circuitcheck/
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── signal.py
│   │   ├── gate.py
│   │   └── circuit.py
│   └── parser/
│       ├── __init__.py
│       └── bench_parser.py
├── tests/
│   ├── test_core.py
│   └── parser/test_bench_parser.py
├── datasets/samples/
│   ├── half_adder.bench
│   └── full_adder.bench
└── docs/implementation_strategy.md
```

## Windows 11 setup (PowerShell)

Open PowerShell in the repository root.

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

If PowerShell blocks virtual-environment activation, use this for the current
PowerShell process, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Alternatively, install the test dependency directly:

```powershell
python -m pip install -r requirements.txt
```

## Run tests

```powershell
python -m pytest
```

Expected successful summary has all tests passing and ends with `passed`.
A failure reports the test name and assertion/exception details; investigate that
specific failure before proceeding.

## Quick parser usage

After installing the package in editable mode:

```powershell
python -c "from circuitcheck import BenchParser; c = BenchParser.parse_file('datasets/samples/half_adder.bench'); print([g.output.name for g in c.topological_order])"
```

Or create a small script:

```python
from circuitcheck import BenchParser

circuit = BenchParser.parse_file("datasets/samples/full_adder.bench")
print("Inputs:", [signal.name for signal in circuit.primary_inputs])
print("Outputs:", [signal.name for signal in circuit.primary_outputs])
print("Topological gate order:", [gate.output.name for gate in circuit.topological_order])
```

## BENCH subset

Supported declarations:

```text
INPUT(A)
OUTPUT(Y)
```

Supported gate assignments:

```text
Y = AND(A, B)
Y = NAND(A, B)
Y = OR(A, B)
Y = NOR(A, B)
Y = XOR(A, B)
Y = XNOR(A, B)
Y = NOT(A)
Y = BUF(A)
Y = BUFF(A)
```

AND/NAND/OR/NOR/XOR/XNOR accept two or more inputs. NOT/BUF/BUFF require exactly
one input. Identifiers start with a letter or underscore and continue with letters,
digits, or underscores. Names are case-sensitive.

Blank lines, `*` comments, `#` comments, and whitespace variations are accepted.
Constants, buses, hierarchy, sequential elements, and general Verilog RTL are not
supported. Malformed statements are rejected rather than silently skipped.

## Core API

- `Signal(name)` validates and represents a net identifier.
- `Gate(gate_type, output, inputs)` creates a gate.
- `Circuit(primary_inputs, primary_outputs, gates)` validates the complete graph.
- `circuit.get_driver(signal)` returns the gate driving a signal, or `None`.
- `circuit.get_dependents(signal)` returns gates consuming a signal.
- `circuit.fanin_cone(signal)` returns the transitive gate fan-in cone.
- `circuit.topological_order` returns the validated gate execution order.
- `circuit.copy()` returns an independent circuit structure.
- `circuit.replace_gate(old_gate, replacement)` replaces one gate only if the
  resulting circuit remains valid and the output net is preserved.

## Scope boundary

Stage 1 is only the foundational architecture and BENCH parser. The later
verification, diagnosis, restricted-repair, and independent re-verification stages
will be implemented separately, without changing the project's stated objectives.
