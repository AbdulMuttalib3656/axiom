# Adapter Authoring Guide

You do not need to give AXIOM your application. You expose one controlled function: given a canonical policy (or its checksum), a state and an action, return ALLOW or DENY. Everything below is defined precisely in `ADAPTER_PROTOCOL.md` and `schemas/adapter_wire.schema.json`.

## 1. Pick a transport
* **HTTP:** a small service with `GET /manifest`, `POST /load` (optional) and `POST /evaluate`. Use a test or staging instance.
* **Process:** a program reading one JSON request per line on stdin and writing one JSON response per line on stdout (`{"cmd":"manifest"}`, `{"cmd":"evaluate", ...}`).

## 2. Describe yourself (manifest)
```json
{"protocol_version":"axiom-adapter/1","name":"payments-authz-staging","version":"2.3.1",
 "ir_versions":["1.0"],"unsupported_ops":["seq"],"deterministic":true,
 "side_effects":"none","policy_binding":"per_request"}
```
List the IR operations you cannot evaluate in `unsupported_ops`; AXIOM then skips policies that use them instead of reporting a divergence.

## 3. Evaluate
Request (abridged): `{"protocol_version":"axiom-adapter/1","request_id":"c-17","policy_checksum":"<sha256>","policy":{...canonical IR...},"state":{...},"action":{...}}`
Response: `{"protocol_version":"axiom-adapter/1","request_id":"c-17","outcome":"ALLOW"}` or `"DENY"`, or `"ERROR"` with `{"error":{"kind":"UNSUPPORTED_FEATURE|INVALID_INPUT|INTERNAL","message":"..."}}`.
Translating the IR into your system's native policy form is your adapter's job and part of what is being tested. Never answer `DENY` to mean "I failed"; answer `ERROR`.

## 4. Minimal Python example (standard library only)
```python
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

MANIFEST = {"protocol_version": "axiom-adapter/1", "name": "example", "version": "0.1.0", "ir_versions": ["1.0"],
            "unsupported_ops": [], "deterministic": True, "side_effects": "none", "policy_binding": "per_request"}

def decide(policy, state, action):
    ...  # call your authorization code here and return "ALLOW" or "DENY"

class H(BaseHTTPRequestHandler):
    def _send(self, obj, code=200):
        body = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        self._send(MANIFEST) if self.path == "/manifest" else self._send({}, 404)
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        try:
            out = decide(req["policy"], req["state"], req["action"])
            self._send({"protocol_version": "axiom-adapter/1", "request_id": req["request_id"], "outcome": out})
        except Exception as e:
            self._send({"protocol_version": "axiom-adapter/1", "request_id": req.get("request_id", ""), "outcome": "ERROR",
                        "error": {"kind": "INTERNAL", "message": str(e)[:200]}})

HTTPServer(("127.0.0.1", 9100), H).serve_forever()
```

## 5. Register and check
Adapters → Register adapter → HTTP, `http://127.0.0.1:9100` → Test connection (conformance vectors run against your adapter) → Enable → use it in an experiment. If you set a token, put its **variable name** in the form (for example `PAYMENTS_AUTHZ_TOKEN`); AXIOM reads the value from its environment and sends it as a bearer token only to that adapter.

## 6. Rules
Deterministic where your system is deterministic; no side effects against production; no state carried between requests; respond within the timeout (default 2 s); keep responses under 64 KiB.
