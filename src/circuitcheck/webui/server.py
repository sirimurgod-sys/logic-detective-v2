from __future__ import annotations

import json
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from circuitcheck import BenchParser
from circuitcheck.adaptive import diagnose_adaptive
from circuitcheck.diagnosis.tester_log_diagnosis import diagnose_tester_log
from circuitcheck.diagnosis.single_gate_multi_fault_afts import (
    diagnose_single_gate_multi_fault_with_afts,
)
from circuitcheck.innovation.tester_log import load_tester_csv_text
from circuitcheck.repair import repair_from_diagnosis
from circuitcheck.simulation import (
    compare_circuits,
    generate_pattern_test_vectors,
    generate_test_vectors,
)
from circuitcheck.verification import (
    render_final_verification_report,
    verify_repaired_circuit,
)

STATIC = Path(__file__).with_name("static")


class AppState:
    def __init__(self):
        self.lock = threading.RLock()
        self.reference = None
        self.faulty = None
        self.reference_name = None
        self.faulty_name = None
        self.diagnosis = None
        self.repair = None
        self.verification = None
        self.events = []
        self.running = False
        self.error = None
        self.status = "Load a golden and faulty BENCH circuit to begin."
        self.max_tests = 12
        self.tester_log_name = None
        self.tester_log_observations = None
        self.tester_log_diagnosis = None
        self.tester_log_running = False
        self.tester_log_error = None
        self.tester_log_status = "Upload a tester CSV to begin."

    def push_event(self, event):
        with self.lock:
            self.events.append(event_to_json(event))
            self.status = event.message

    def snapshot(self):
        with self.lock:
            return {
                "reference": circuit_to_json(self.reference, self.reference_name),
                "faulty": circuit_to_json(self.faulty, self.faulty_name),
                "running": self.running,
                "status": self.status,
                "error": self.error,
                "events": list(self.events),
                "diagnosis": diagnosis_to_json(self.diagnosis),
                "repair": repair_to_json(self.repair),
                "verification": verification_to_json(self.verification),
                "max_tests": self.max_tests,
                "tester_log": {
                    "filename": self.tester_log_name,
                    "observation_count": (
                        len(self.tester_log_observations)
                        if self.tester_log_observations is not None
                        else 0
                    ),
                    "running": self.tester_log_running,
                    "error": self.tester_log_error,
                    "status": self.tester_log_status,
                    "diagnosis": tester_log_diagnosis_to_json(
                        self.tester_log_diagnosis
                    ),
                },
            }


STATE = AppState()


def circuit_to_json(circuit, filename=None):
    if circuit is None:
        return None
    return {
        "filename": filename,
        "inputs": [s.name for s in circuit.primary_inputs],
        "outputs": [s.name for s in circuit.primary_outputs],
        "gates": [
            {
                "output": g.output.name,
                "type": g.gate_type.value,
                "inputs": [s.name for s in g.inputs],
            }
            for g in circuit.topological_order
        ],
    }


def upload_tester_log(filename, content):
    observations = load_tester_csv_text(content)
    with STATE.lock:
        STATE.tester_log_name = filename
        STATE.tester_log_observations = tuple(observations)
        STATE.tester_log_diagnosis = None
        STATE.tester_log_error = None
        STATE.tester_log_status = (
            f"Loaded {len(observations)} tester observations."
        )
        return STATE.snapshot()


def start_tester_log_analysis():
    with STATE.lock:
        if STATE.reference is None:
            raise ValueError("Load a golden reference BENCH first.")
        if not STATE.tester_log_observations:
            raise ValueError("Upload a tester CSV first.")
        if STATE.running or STATE.tester_log_running:
            raise ValueError("Another diagnosis is already running.")

        reference = STATE.reference
        observations = STATE.tester_log_observations
        STATE.tester_log_running = True
        STATE.tester_log_error = None
        STATE.tester_log_status = "Running tester-log diagnosis..."

    def worker():
        try:
            result = diagnose_tester_log(reference, observations)
        except Exception as exc:
            with STATE.lock:
                STATE.tester_log_running = False
                STATE.tester_log_error = f"{type(exc).__name__}: {exc}"
                STATE.tester_log_status = "Tester-log diagnosis failed."
        else:
            with STATE.lock:
                STATE.tester_log_diagnosis = result
                STATE.tester_log_running = False
                STATE.tester_log_status = "Tester-log diagnosis completed."

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()


def event_to_json(event):
    vector = (
        {s.name: int(v) for s, v in event.vector.assignments}
        if event.vector is not None
        else None
    )
    return {
        "kind": event.kind,
        "message": event.message,
        "iteration": event.iteration,
        "vector": vector,
        "predicted_signatures": {
            label: {name: int(value) for name, value in signature}
            for label, signature in event.predicted_signatures
        },
        "actual_signature": {
            name: int(value) for name, value in event.actual_signature
        },
        "eliminated": list(event.eliminated),
        "remaining": list(event.remaining),
        "selection_reason": event.selection_reason,
        "candidate_vectors_evaluated": event.candidate_vectors_evaluated,
        "largest_partition": event.largest_partition,
        "separated_pairs": event.separated_pairs,
        "prediction_simulations": event.prediction_simulations,
        "estimated_prediction_cost": event.estimated_prediction_cost,
    }


def diagnosis_to_json(result):
    if result is None:
        return None
    a = result.adaptive
    return {
        "status": a.status.value,
        "reason": a.reason,
        "initial_hypotheses": [h.label for h in a.initial_hypotheses],
        "after_initial_evidence": [
            h.label for h in a.hypotheses_after_initial_evidence
        ],
        "remaining": [h.label for h in a.remaining_hypotheses],
        "eliminated_initial": [
            h.label for h in a.eliminated_by_initial_evidence
        ],
        "candidate_pool_size": a.candidate_pool_size,
        "candidate_pool_exhaustive": a.candidate_pool_exhaustive,
        "prediction_simulations": a.prediction_simulations,
        "actual_faulty_executions": a.actual_faulty_executions,
        "elapsed_seconds": round(a.elapsed_seconds, 6),
        "rankings": [
            {
                "rank": x.rank,
                "gate": x.gate.output.name,
                "gate_type": x.gate.gate_type.value,
                "score": round(x.score, 4),
            }
            for x in result.rankings
        ],
        "training_vectors": [vector_to_json(v) for v in result.training_vectors],
    }


def vector_to_json(vector):
    return {s.name: int(v) for s, v in vector.assignments}


def tester_log_diagnosis_to_json(result):
    """Serialize tester-log diagnosis results for the browser UI."""
    if result is None:
        return None

    comparison = result.comparison
    recommendation = result.next_test_recommendation

    cases = []
    for index, case in enumerate(comparison.cases, start=1):
        cases.append({
            "test_number": index,
            "vector": vector_to_json(case.vector),
            "expected_outputs": {
                signal.name: int(value)
                for signal, value in case.expected_outputs.items()
            },
            "actual_outputs": {
                signal.name: int(value)
                for signal, value in case.actual_outputs.items()
            },
            "mismatches": [
                signal.name for signal in case.mismatching_outputs
            ],
            "passed": case.passed,
        })

    predicted_outputs = {
        label: {
            signal.name: int(value) for signal, value in outputs
        }
        for label, outputs in recommendation.predicted_outputs
    }

    return {
        "checked_count": len(comparison.cases),
        "passed_count": comparison.passed_count,
        "failed_count": comparison.failed_count,
        "cases": cases,
        "rankings": [
            {
                "rank": item.rank,
                "gate": item.gate.output.name,
                "gate_type": item.gate.gate_type.value,
                "score": item.score,
            }
            for item in result.rankings
        ],
        "hypotheses": [item.label for item in result.hypotheses],
        "remaining_hypotheses": [
            item.label for item in result.remaining_hypotheses
        ],
        "recommendation": {
            "status": recommendation.status,
            "reason": recommendation.reason,
            "vector": (
                vector_to_json(recommendation.recommended_vector)
                if recommendation.recommended_vector is not None
                else None
            ),
            "predicted_outputs": predicted_outputs,
            "largest_partition": recommendation.largest_partition,
            "separated_pairs": recommendation.separated_pairs,
            "candidate_vectors_evaluated": (
                recommendation.candidate_vectors_evaluated
            ),
            "prediction_simulations": recommendation.prediction_simulations,
            "candidate_pool_exhaustive": (
    recommendation.candidate_pool_exhaustive
),
},
}
def repair_to_json(result):
    if result is None:
        return None
    changed = []
    if result.accepted and result.repaired_circuit is not None:
        for before in STATE.faulty.gates:
            after = result.repaired_circuit.get_driver(before.output)
            if after and after.gate_type != before.gate_type:
                changed.append({"gate": before.output.name, "before": before.gate_type.value,
                                "after": after.gate_type.value})
    return {"accepted": result.accepted, "reason": result.reason,
            "candidate_count": len(result.candidates), "changes": changed,
            "candidates": [{"hypothesis": c.hypothesis.label,
                            "passed_training": c.passed_training,
                            "passed_fresh": c.passed_fresh_verification,
                            "fresh_passed": c.fresh_passed_count,
                            "fresh_failed": c.fresh_failed_count} for c in result.candidates]}


def verification_to_json(result):
    if result is None:
        return None
    return {"passed": result.passed, "reason": result.reason,
            "checked": result.checked_count, "passed_count": result.passed_count,
            "failed_count": result.failed_count,
            "report": render_final_verification_report(result)}


def _unique_unused_vectors(reference, used, limit=16):
    width = len(reference.primary_inputs)
    total = 1 << width
    if total <= 65_536:
        pool = generate_test_vectors(reference, max_vectors=65_536)
    else:
        from circuitcheck.simulation import generate_random_test_vectors
        pool = generate_random_test_vectors(reference, min(total, 512), seed=441)
    order = tuple(reference.primary_inputs)
    used_keys = {tuple(dict(v.assignments)[s] for s in order) for v in used}
    out, seen = [], set(used_keys)
    for vector in pool:
        key = tuple(dict(vector.assignments)[s] for s in order)
        if key not in seen:
            seen.add(key); out.append(vector)
            if len(out) >= limit: break
    return tuple(out)


def start_analysis(max_tests=12):
    with STATE.lock:
        if STATE.running:
            raise ValueError("An analysis is already running.")
        if STATE.reference is None or STATE.faulty is None:
            raise ValueError("Load both reference and faulty BENCH circuits first.")
        if set(STATE.reference.primary_inputs) != set(STATE.faulty.primary_inputs) or set(STATE.reference.primary_outputs) != set(STATE.faulty.primary_outputs):
            raise ValueError("Reference and faulty circuits must have identical primary inputs and outputs.")
        STATE.running = True
        STATE.error = None
        STATE.events = []
        STATE.diagnosis = STATE.repair = STATE.verification = None
        STATE.max_tests = max(0, min(int(max_tests), 256))
        STATE.status = "Starting AFTS diagnosisΓÇª"

    def worker():
        try:
            patterns = generate_pattern_test_vectors(STATE.reference)
            # Choose one deterministic pattern that actually exposes the supplied
            # reference/faulty difference. This preserves unused patterns for AFTS.
            failing = [v for v in patterns
                       if compare_circuits(STATE.reference, STATE.faulty, (v,)).failed_count]
            initial = (failing[0],) if failing else tuple(patterns)
            result = diagnose_adaptive(
                STATE.reference, STATE.faulty, initial,
                max_candidate_vectors=65_536, max_tests=STATE.max_tests,
                max_prediction_simulations=250_000, on_event=STATE.push_event)
            with STATE.lock:
                STATE.diagnosis = result
                STATE.status = f"AFTS finished: {result.adaptive.status.value} ΓÇö {result.adaptive.reason}"
        except Exception as exc:
            with STATE.lock:
                STATE.error = f"{type(exc).__name__}: {exc}"
                STATE.status = "Analysis failed."
        finally:
            with STATE.lock:
                STATE.running = False

    threading.Thread(target=worker, daemon=True).start()


def attempt_stage4():
    with STATE.lock:
        if STATE.running:
            raise ValueError("Wait for the current operation to finish.")
        if STATE.diagnosis is None:
            raise ValueError("Run diagnosis first.")
        if STATE.diagnosis.adaptive.status.value != "UNIQUE":
            raise ValueError("Restricted repair is withheld because AFTS did not leave one supported hypothesis.")
        ref, faulty, diagnosis = STATE.reference, STATE.faulty, STATE.diagnosis
        training = diagnosis.training_vectors
    # Reserve at least one vector for Stage 5 holdout.
    fresh_pool = _unique_unused_vectors(ref, training, limit=32)
    if len(fresh_pool) < 2:
        raise ValueError("Not enough unused input vectors to keep Stage 4 and Stage 5 evidence separate.")
    fresh_count = min(8, len(fresh_pool) - 1)
    result = repair_from_diagnosis(ref, faulty, diagnosis, training,
                                   fresh_vector_count=fresh_count, seed=2026)
    with STATE.lock:
        STATE.repair = result
        STATE.verification = None
        STATE.status = "Stage 4 repair accepted." if result.accepted else "Stage 4 repair not accepted."


def attempt_stage5():
    with STATE.lock:
        if STATE.repair is None or not STATE.repair.accepted:
            raise ValueError("Stage 5 requires an accepted Stage 4 repair.")
        ref, repair = STATE.reference, STATE.repair
        used = tuple(repair.training_vectors) + tuple(repair.verification_vectors)
    holdout = _unique_unused_vectors(ref, used, limit=16)
    if not holdout:
        raise ValueError("No independent holdout vectors remain; Stage 5 cannot reuse earlier evidence.")
    result = verify_repaired_circuit(ref, repair, holdout)
    with STATE.lock:
        STATE.verification = result
        STATE.status = "Stage 5 PASS." if result.passed else "Stage 5 FAIL ΓÇö do not declare the repair verified."


class Handler(BaseHTTPRequestHandler):
    server_version = "CircuitCheckLocal/1.0"

    def log_message(self, *_args):
        pass

    def _send(self, status, payload, content_type="application/json; charset=utf-8"):
        data = payload if isinstance(payload, bytes) else (json.dumps(payload).encode("utf-8") if content_type.startswith("application/json") else payload.encode("utf-8"))
        self.send_response(status); self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data))); self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 5_000_000: raise ValueError("Request body is too large (5 MB limit).")
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/state":
            self._send(200, STATE.snapshot()); return
        if path == "/":
            target = STATIC / "index.html"
        elif path in ("/app.js", "/styles.css"):
            target = STATIC / path.lstrip("/")
        else:
            self._send(404, {"error": "Not found"}); return
        try: self._send(200, target.read_bytes(), "text/html; charset=utf-8" if target.suffix == ".html" else "text/javascript; charset=utf-8" if target.suffix == ".js" else "text/css; charset=utf-8")
        except OSError: self._send(404, {"error": "Static asset missing"})

    def do_POST(self):
        try:
            body = self._body(); path = urlparse(self.path).path

            if path == "/api/tester-upload":
                filename = body.get("filename", "tester_log.csv")
                content = body.get("content", "")
                snapshot = upload_tester_log(filename, content)
                self._send(200, {"ok": True, "state": snapshot})
                return

            if path == "/api/tester-analyze":
                start_tester_log_analysis()
                self._send(202, {"ok": True})
                return

            if path == "/api/upload":
                kind = body.get("kind"); content = body.get("content", "")
                if kind not in ("reference", "faulty"): raise ValueError("kind must be 'reference' or 'faulty'.")
                circuit = BenchParser.parse_text(content)
                with STATE.lock:
                    if kind == "reference": STATE.reference, STATE.reference_name = circuit, body.get("filename", "reference.bench")
                    else: STATE.faulty, STATE.faulty_name = circuit, body.get("filename", "faulty.bench")
                    STATE.diagnosis = STATE.repair = STATE.verification = None
                    STATE.status = f"{kind.title()} circuit loaded ({len(circuit.gates)} gates)."
                self._send(200, {"ok": True, "state": STATE.snapshot()}); return
            if path == "/api/analyze":
                start_analysis(body.get("max_tests", 12)); self._send(202, {"ok": True}); return
            if path == "/api/repair":
                attempt_stage4(); self._send(200, {"ok": True, "state": STATE.snapshot()}); return
            if path == "/api/verify":
                attempt_stage5(); self._send(200, {"ok": True, "state": STATE.snapshot()}); return
            self._send(404, {"error": "Not found"})
        except Exception as exc:
            self._send(400, {"error": f"{type(exc).__name__}: {exc}"})


def main(host="127.0.0.1", port=8765):
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"CircuitCheck browser UI running at http://{host}:{port}")
    print("Local-only server. Press Ctrl+C to stop.")
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()


if __name__ == "__main__":
    main()
