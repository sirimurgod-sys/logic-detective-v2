# CircuitCheck Stage 2 – Implementation Notes

## Compatibility decision

Stage 2 was implemented against the actual Stage 1 source API:

- `Signal` is a frozen, ordered dataclass with a validated `name`.
- `GateType` is the nine-member string enum: `AND`, `NAND`, `OR`, `NOR`, `XOR`,
  `XNOR`, `NOT`, `BUF`, and `BUFF`.
- `Gate` is a frozen dataclass with `gate_type`, `output`, and ordered `inputs`.
- `Circuit` accepts `primary_inputs`, `primary_outputs`, and `gates`; it validates
  and indexes the graph and exposes `topological_order`.
- `BenchParser.parse_text` and `BenchParser.parse_file` return validated `Circuit`
  instances.

No Stage 1 Python source file was modified. Stage 2 lives under
`src/circuitcheck/simulation/` and imports the existing core types.

## Included functionality

1. **Gate logic:** evaluates all nine supported primitives, including multi-input
   AND-family, OR-family, and parity XOR/XNOR operations.
2. **Circuit simulation:** accepts a complete primary-input assignment and
   evaluates gates in `Circuit.topological_order`.
3. **Test-vector generation:** exhaustively enumerates binary assignments in the
   exact order of `Circuit.primary_inputs`.
4. **Expected outputs:** simulates each vector and records only the declared
   primary outputs while retaining the source vector association.
5. **Validation:** rejects malformed assignments and protects exhaustive
   generation with a configurable maximum-vector limit.

## Deliberate boundaries

- Combinational circuits only, consistent with Stage 1.
- Binary logic only; values are strict Python booleans.
- Exhaustive vectors only; random, constrained, and ATPG vector generation are
  outside this stage.
- No fault injection, detection, tracing, ranking, diagnosis, or repair.
- No changes to the Stage 1 parser grammar or circuit data model.

## Determinism

Input-vector order follows primary-input declaration order. For each input, the
binary sequence is `False` then `True`. Gate evaluation follows the circuit's
existing stable topological order. Output maps follow primary-output declaration
order.
