"""Command-line interface: ``logic-detective`` (or ``python -m circuitcheck``)."""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from circuitcheck.campaign import render_campaign_table, run_campaign, summarise
from circuitcheck.faults import inject_gate_substitution, random_fault
from circuitcheck.parser import write_bench_file
from circuitcheck.pipeline import (
    PipelineConfig,
    PipelineInputError,
    load_circuit,
    render_markdown,
    render_summary,
    result_to_dict,
    run_pipeline,
)


def benchmark_dir() -> Path | None:
    """Locate datasets/benchmarks next to the source tree or in the working directory."""
    for base in (Path(__file__).resolve().parents[2], Path.cwd()):
        candidate = base / "datasets" / "benchmarks"
        if candidate.is_dir():
            return candidate
    return None


def resolve_circuit(name: str) -> Path:
    """A path to a .bench file, or the name of a bundled benchmark such as ``adder4``."""
    direct = Path(name)
    if direct.is_file():
        return direct
    folder = benchmark_dir()
    if folder is not None:
        for candidate in (folder / name, folder / f"{name}.bench"):
            if candidate.is_file():
                return candidate
    available = ", ".join(p.stem for p in sorted(folder.glob("*.bench"))) if folder else "none found"
    raise PipelineInputError(f"No such circuit file or benchmark: '{name}'. Bundled benchmarks: {available}")


def _config_from(args: argparse.Namespace) -> PipelineConfig:
    detection = args.detection_vectors
    try:
        return PipelineConfig(
            seed=args.seed, exhaustive_max_inputs=args.exhaustive_max_inputs,
            detection_vectors=detection,
            max_detection_vectors=max(detection, PipelineConfig().max_detection_vectors))
    except ValueError as exc:
        raise PipelineInputError(str(exc)) from exc


def _write_text(path: str, text: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")


def cmd_diagnose(args: argparse.Namespace) -> int:
    golden_path, faulty_path = resolve_circuit(args.golden), resolve_circuit(args.faulty)
    result = run_pipeline(load_circuit(golden_path), load_circuit(faulty_path), _config_from(args))
    names = {"golden_name": golden_path.name, "faulty_name": faulty_path.name}
    print(render_summary(result, **names))
    if args.report:
        _write_text(args.report, render_markdown(result, **names))
        print(f"report written to {args.report}")
    if args.json:
        _write_text(args.json, json.dumps(result_to_dict(result, **names), indent=2) + "\n")
        print(f"json written to {args.json}")
    if args.html:
        from circuitcheck.pipeline.html import render_html
        _write_text(args.html, render_html(result, **names))
        print(f"html report written to {args.html}")
    if args.repaired:
        if result.repaired:
            write_bench_file(result.repair.repaired_circuit, args.repaired,
                             title=f"Repaired copy of {faulty_path.name}")
            print(f"repaired netlist written to {args.repaired}")
        else:
            print("no repaired netlist written: no repair was accepted", file=sys.stderr)
    return 0


def _inject(args: argparse.Namespace, golden):
    if args.gate:
        if not args.to:
            raise PipelineInputError("--gate needs --to <GATE_TYPE>")
        return inject_gate_substitution(golden, args.gate, args.to)
    return random_fault(golden, seed=args.seed)


def cmd_inject(args: argparse.Namespace) -> int:
    path = resolve_circuit(args.golden)
    faulty, fault = _inject(args, load_circuit(path))
    write_bench_file(faulty, args.output, title=f"Faulty copy of {path.name} (made by 'logic-detective inject')")
    print(f"injected: gate {fault.gate_output}: {fault.original_type.value} -> {fault.replacement_type.value}")
    print(f"written to {args.output}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    path = resolve_circuit(args.circuit)
    golden = load_circuit(path)
    faulty, fault = _inject(args, golden)
    print(f"Injected fault (hidden from the detective): gate {fault.gate_output}: "
          f"{fault.original_type.value} -> {fault.replacement_type.value}\n")
    result = run_pipeline(golden, faulty, _config_from(args))
    names = {"golden_name": path.name, "faulty_name": f"{path.stem}_faulty"}
    print(render_summary(result, **names))
    found = fault.gate_output.name in result.fault_gates
    exact = found and len(result.localised) == 1
    print("SCORE:", "the detective found the injected fault exactly" if exact else
          "the injected gate is among the candidates" if found else "the detective did NOT find the injected fault")
    if args.out:
        out = Path(args.out)
        write_bench_file(golden, out / f"{path.stem}_golden.bench", title=f"Golden {path.name}")
        write_bench_file(faulty, out / f"{path.stem}_faulty.bench", title=f"Faulty copy of {path.name}")
        _write_text(str(out / "report.md"), render_markdown(result, **names))
        _write_text(str(out / "result.json"), json.dumps(result_to_dict(result, **names), indent=2) + "\n")
        from circuitcheck.pipeline.html import render_html
        _write_text(str(out / "report.html"), render_html(result, **names))
        print(f"files written to {out}")
    return 0 if found else 1


def _campaign_job(job: tuple) -> tuple[dict, list[dict]]:
    name, max_faults, seed = job
    golden = load_circuit(resolve_circuit(name))
    outcomes = run_campaign(golden, name, max_faults=max_faults, seed=seed)
    return summarise(outcomes), [asdict(o) for o in outcomes]


def cmd_campaign(args: argparse.Namespace) -> int:
    names = args.circuits
    if not names:
        folder = benchmark_dir()
        if folder is None:
            raise PipelineInputError("No benchmark folder found; pass circuit files explicitly")
        names = [p.stem for p in sorted(folder.glob("*.bench"))]
    max_faults = None if args.all_faults else args.max_faults
    jobs = [(name, max_faults, args.seed) for name in names]
    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(_campaign_job, jobs))
    else:
        results = []
        for job in jobs:
            print(f"running {job[0]} ...", file=sys.stderr, flush=True)
            results.append(_campaign_job(job))
    table = render_campaign_table([summary for summary, _ in results])
    print(table)
    if args.markdown:
        _write_text(args.markdown, table)
    if args.json:
        _write_text(args.json, json.dumps(
            [{"summary": s, "outcomes": o} for s, o in results], indent=2) + "\n")
    bugs = sum(s["counts"]["wrong"] + s["counts"]["out_of_model"] for s, _ in results)
    if bugs:
        print(f"WARNING: {bugs} in-model fault(s) were mis-diagnosed; this should not happen.", file=sys.stderr)
    return 1 if bugs else 0


def cmd_list(args: argparse.Namespace) -> int:
    folder = benchmark_dir()
    if folder is None:
        raise PipelineInputError("No datasets/benchmarks folder found")
    for path in sorted(folder.glob("*.bench")):
        circuit = load_circuit(path)
        print(f"{path.stem:14s} {len(circuit.primary_inputs):3d} inputs  "
              f"{len(circuit.primary_outputs):3d} outputs  {len(circuit.gates):4d} gates")
    return 0


def _add_run_options(sub: argparse.ArgumentParser) -> None:
    defaults = PipelineConfig()
    sub.add_argument("--seed", type=int, default=defaults.seed, help="random seed (default %(default)s)")
    sub.add_argument("--exhaustive-max-inputs", type=int, default=defaults.exhaustive_max_inputs,
                     help="test every input combination up to this many inputs (default %(default)s)")
    sub.add_argument("--detection-vectors", type=int, default=defaults.detection_vectors,
                     help="random vectors for larger circuits (default %(default)s)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="logic-detective",
        description="Find, locate and repair a gate fault by comparing a faulty circuit with its golden reference.")
    commands = parser.add_subparsers(dest="command", required=True)

    diagnose = commands.add_parser("diagnose", help="locate the fault in FAULTY, using GOLDEN as reference")
    diagnose.add_argument("golden", help=".bench file or bundled benchmark name")
    diagnose.add_argument("faulty", help=".bench file")
    diagnose.add_argument("--report", metavar="FILE.md", help="write a Markdown report")
    diagnose.add_argument("--json", metavar="FILE.json", help="write the result as JSON")
    diagnose.add_argument("--html", metavar="FILE.html", help="write an HTML report with a circuit diagram")
    diagnose.add_argument("--repaired", metavar="FILE.bench", help="write the repaired netlist if a repair is accepted")
    _add_run_options(diagnose)
    diagnose.set_defaults(func=cmd_diagnose)

    inject = commands.add_parser("inject", help="make a faulty copy of a circuit")
    inject.add_argument("golden")
    inject.add_argument("-o", "--output", required=True, metavar="FILE.bench")
    inject.add_argument("--gate", help="net driven by the gate to break")
    inject.add_argument("--to", help="gate type to replace it with, e.g. NOR")
    inject.add_argument("--seed", type=int, default=2026, help="seed for a random fault (default %(default)s)")
    inject.set_defaults(func=cmd_inject)

    demo = commands.add_parser("demo", help="inject a random fault into a circuit and let the detective find it")
    demo.add_argument("circuit", nargs="?", default="adder4", help="bundled benchmark name or .bench file (default adder4)")
    demo.add_argument("--gate")
    demo.add_argument("--to")
    demo.add_argument("--out", metavar="DIR", help="also write netlists and reports to DIR")
    _add_run_options(demo)
    demo.set_defaults(func=cmd_demo)

    campaign = commands.add_parser("campaign", help="score the detective over many injected faults")
    campaign.add_argument("circuits", nargs="*", help="benchmark names or files (default: all bundled)")
    campaign.add_argument("--max-faults", type=int, default=40, help="faults per circuit (default %(default)s)")
    campaign.add_argument("--all-faults", action="store_true", help="inject every possible fault")
    campaign.add_argument("--seed", type=int, default=2026)
    campaign.add_argument("--jobs", type=int, default=1, help="parallel worker processes")
    campaign.add_argument("--markdown", metavar="FILE.md")
    campaign.add_argument("--json", metavar="FILE.json")
    campaign.set_defaults(func=cmd_campaign)

    listing = commands.add_parser("list", help="list the bundled benchmark circuits")
    listing.set_defaults(func=cmd_list)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (PipelineInputError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
