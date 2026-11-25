#!/usr/bin/env python3
"""Example external adapter for the AXIOM Adapter Protocol (docs/ADAPTER_PROTOCOL.md, docs/ADAPTER_AUTHORING_GUIDE.md).

Transports:  --transport http --port 9100     (GET /manifest, POST /load, POST /evaluate)
             --transport stdio                (newline-delimited JSON: {"cmd": "manifest" | "load" | "evaluate", ...})
Demonstration options:
  --fault <fault id>      evaluate with a known seeded defect (for example transfer.T1.04) to produce real divergences
  --binding load_then_evaluate
  --misbehave malformed|slow|crash|oversize|badid|error   deliberately violate the protocol (used by AXIOM's tests)

Decision logic is a placeholder: it reuses AXIOM's reference bytecode VM when AXIOM's backend is importable
(set PYTHONPATH to ../backend). A real adapter would call the developer's own authorization code in decide().
"""
from __future__ import annotations
import argparse, json, os, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from axiom.adapters.ref_vm import VmEngine            # noqa: E402  (placeholder decision engine)
from axiom.faults.catalog import BY_ID, mutate        # noqa: E402
from axiom.faults.inputs import INPUTS                # noqa: E402

PROTOCOL = "axiom-adapter/1"
ARGS = None
ENGINE = VmEngine()
POLICIES: dict[str, dict] = {}

def manifest() -> dict:
    return {"protocol_version": PROTOCOL, "name": ARGS.name, "version": "1.0.0", "ir_versions": ["1.0"], "unsupported_ops": [], "deterministic": True, "side_effects": "none",
            "policy_binding": ARGS.binding, "description": "Example AXIOM adapter" + (f" with seeded defect {ARGS.fault}" if ARGS.fault else "")}

def decide(policy: dict, state: dict, action: dict) -> str:
    """Replace this function with a call into your own authorization code."""
    if ARGS.fault:
        f = BY_ID[ARGS.fault]
        if policy.get("policy_id") != f.policy_id: raise ValueError(f"defect {f.id} applies to {f.policy_id}")
        if f.input_transform: state, action = INPUTS[f.input_transform](state, action)
        policy = mutate(policy, f)
    return ENGINE.evaluate(f"{ARGS.name}:{policy['policy_id']}:{hash(json.dumps(policy, sort_keys=True))}", policy, state, action)

def handle_load(req: dict) -> dict:
    POLICIES[req["policy_checksum"]] = req["policy"]
    return {"protocol_version": PROTOCOL, "loaded": True, "policy_checksum": req["policy_checksum"]}

def handle_evaluate(req: dict):
    mis = ARGS.misbehave
    if mis == "slow": time.sleep(5)
    if mis == "crash": os._exit(3)
    if mis == "malformed": return "this is not json"
    if mis == "oversize": return {"protocol_version": PROTOCOL, "request_id": req["request_id"], "outcome": "ALLOW", "metadata": {"pad": "x" * 200_000}}
    if mis == "badid": return {"protocol_version": PROTOCOL, "request_id": "wrong", "outcome": "ALLOW"}
    if mis == "error": return {"protocol_version": PROTOCOL, "request_id": req["request_id"], "outcome": "ERROR", "error": {"kind": "INTERNAL", "message": "simulated failure"}}
    try:
        policy = req.get("policy") or POLICIES[req["policy_checksum"]]
        return {"protocol_version": PROTOCOL, "request_id": req["request_id"], "outcome": decide(policy, req["state"], req["action"])}
    except Exception as e:
        return {"protocol_version": PROTOCOL, "request_id": req.get("request_id", ""), "outcome": "ERROR", "error": {"kind": "INTERNAL", "message": str(e)[:200]}}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, obj, code=200):
        body = obj.encode() if isinstance(obj, str) else json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == "/manifest": self._send(manifest())
        elif self.path == "/redirect": self.send_response(302); self.send_header("Location", "http://127.0.0.1:1/"); self.end_headers()
        else: self._send({}, 404)
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/load": self._send(handle_load(req))
        elif self.path == "/evaluate": self._send(handle_evaluate(req))
        else: self._send({}, 404)

def serve_stdio():
    for line in sys.stdin:
        req = json.loads(line); cmd = req.get("cmd")
        out = manifest() if cmd == "manifest" else handle_load(req) if cmd == "load" else handle_evaluate(req)
        sys.stdout.write((out if isinstance(out, str) else json.dumps(out)) + "\n"); sys.stdout.flush()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--transport", choices=["http", "stdio"], default="http"); ap.add_argument("--port", type=int, default=9100); ap.add_argument("--name", default="example-adapter")
    ap.add_argument("--fault"); ap.add_argument("--binding", choices=["per_request", "load_then_evaluate"], default="per_request"); ap.add_argument("--misbehave")
    ARGS = ap.parse_args()
    if ARGS.transport == "stdio": serve_stdio()
    else: HTTPServer(("127.0.0.1", ARGS.port), H).serve_forever()
