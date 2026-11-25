#!/usr/bin/env python3
"""AXIOM adapter for Open Policy Agent: translates the canonical IR into Rego and evaluates it with a real OPA server.

This is a heterogeneous implementation: the decision is made by OPA's engine, not by AXIOM code, and the IR -> Rego
translation below is written from docs/IR_SPEC.md only. It deliberately imports nothing from AXIOM's backend.

    python adapters_example/get_opa.py                                  # once: download and verify the opa binary
    python adapters_example/opa_adapter.py --transport http --port 9200  # then register http://127.0.0.1:9200
    python adapters_example/opa_adapter.py --transport stdio            # or register as a process adapter
    python adapters_example/opa_adapter.py --emit-rego examples/policies/transfer-v1.json   # print the Rego only

The opa binary is found via --opa, $OPA_PATH, adapters_example/bin/opa[.exe], then PATH.

Translation (IR_SPEC section -> Rego):
* every predicate node becomes a function  p<N>(ev) that is true or undefined; `ev` is the current history event
  (null outside an event scope). `and` -> one body, `or` -> one body per operand, `not` -> `not p(ev)`.
* absence (section 6) maps onto Rego's undefined: a reference to a missing optional field is undefined, so arithmetic
  on it is undefined and any comparison with it fails (false), including `!=`; `not` of such a comparison is true.
* sum/count use ARRAY comprehensions (a set would collapse identical events); seq uses list indices i < j.
* approval windows are start-inclusive, end-exclusive (section 4.1). Decision: forbid wins, then permit, else DENY.

--translation naive deliberately reproduces three mistakes that are easy to make when writing Rego by hand, so the
real OPA engine produces real divergences for demonstrations and tests (the policy still compiles and looks right):
  NAIVE-1  aggregates over a SET comprehension: two events with the same amount are summed/counted once
  NAIVE-2  `ne` written as `not a == b`: true when the optional field is absent (spec: false, section 6)
  NAIVE-3  approval expiry inclusive (`now <= valid_until`; spec: exclusive, section 4.1)
"""
from __future__ import annotations
import argparse, hashlib, http.client, json, os, platform, shutil, socket, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROTOCOL = "axiom-adapter/1"
HERE = Path(__file__).resolve().parent
CMP = {"eq": "==", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}

# ===================================================================================== IR -> Rego
class RegoCompiler:
    def __init__(self, policy: dict, package: str, naive: bool = False):
        self.policy, self.package, self.naive = policy, package, naive
        self.consts = policy.get("constants", {})
        self.funcs: list[str] = []
        self.n = 0

    def _fresh(self, prefix: str) -> str:
        self.n += 1
        return f"{prefix}{self.n}"

    @staticmethod
    def lit(v) -> str:
        if isinstance(v, bool): return "true" if v else "false"
        if isinstance(v, int): return str(v)
        if isinstance(v, str): return json.dumps(v)          # JSON string syntax is valid Rego string syntax
        raise ValueError(f"unsupported literal {v!r}")

    @staticmethod
    def path(p: str, ev: str) -> str:
        head, _, rest = p.partition(".")
        if head == "event": return f"{ev}[{json.dumps(rest)}]"
        if head == "action":
            if rest.startswith("params."): return f"input.action.params[{json.dumps(rest[7:])}]"
            if rest in ("type", "subject", "resource"): return f"input.action.{rest}"
        if head == "state":
            if rest == "now": return "input.state.now"
            if rest.startswith("facts."): return f"input.state.facts[{json.dumps(rest[6:])}]"
        raise ValueError(f"unsupported path {p}")

    # ---------------------------------------------------------------- values (int / bool / string terms)
    def val(self, n: dict, ev: str) -> str:
        op = n["op"]
        if op == "lit": return self.lit(n["value"])
        if op == "const": return self.lit(self.consts[n["name"]])
        if op == "ref": return self.path(n["path"], ev)
        if op == "add": return "(" + " + ".join(self.val(a, ev) for a in n["args"]) + ")"
        if op == "sub": return f"({self.val(n['args'][0], ev)} - {self.val(n['args'][1], ev)})"
        if op == "neg": return f"(0 - {self.val(n['args'][0], ev)})"
        if op in ("sum", "count"):
            x = self._fresh("x"); w = self.pred(n["where"])
            item = f"{x}[{json.dumps(n['field'])}]" if op == "sum" else "1"
            fn = "sum" if op == "sum" else "count"
            if self.naive:   # NAIVE-1: a set comprehension; equal values from different events collapse into one
                return f"{fn}({{{item if op == 'sum' else x} | some {x} in input.state.history; {w}({x})}})"
            return f"{fn}([{item} | some {x} in input.state.history; {w}({x})])"
        raise ValueError(f"'{op}' is not a value expression")

    # ---------------------------------------------------------------- predicates -> named functions
    def _def(self, bodies: list[str]) -> str:
        name = self._fresh("p")
        for b in bodies:
            self.funcs.append(f"{name}(ev) if {{\n\t{b}\n}}")
        if not bodies:                                    # never true: keep the name defined
            self.funcs.append(f"{name}(ev) if {{\n\tfalse\n}}")
        return name

    def pred(self, n: dict) -> str:
        op = n["op"]
        if op == "lit":
            return self._def(["true"] if n["value"] is True else [])
        if op in CMP:
            a, b = (self.val(x, "ev") for x in n["args"])
            if self.naive and op == "ne":   # NAIVE-2: "not equal" written as negated equality; true when the field is absent
                return self._def([f"not {a} == {b}"])
            return self._def([f"{a} {CMP[op]} {b}"])
        if op == "and":
            parts = [self.pred(a) for a in n["args"]]
            return self._def(["; ".join(f"{p}(ev)" for p in parts)])
        if op == "or":
            parts = [self.pred(a) for a in n["args"]]
            return self._def([f"{p}(ev)" for p in parts])
        if op == "not":
            p = self.pred(n["args"][0])
            return self._def([f"not {p}(ev)"])
        if op == "present":
            head, _, rest = n["path"].partition(".")
            obj, key = ("input.action.params", rest[7:]) if head == "action" else ("input.state.facts", rest[6:])
            return self._def([f"{json.dumps(key)} in object.keys({obj})"])
        if op == "exists":
            x = self._fresh("x"); w = self.pred(n["where"])
            return self._def([f"some {x} in input.state.history; {w}({x})"])
        if op == "seq":
            f, t = self.pred(n["first"]), self.pred(n["then"])
            i, a, j, b = self._fresh("i"), self._fresh("a"), self._fresh("j"), self._fresh("b")
            return self._def([f"some {i}, {a} in input.state.history; {f}({a}); some {j}, {b} in input.state.history; {i} < {j}; {t}({b})"])
        if op == "approval_valid":
            a = self._fresh("ap")
            conds = [f"some {a} in input.state.approvals", f"{a}.kind == {json.dumps(n['kind'])}", f'{a}.status == "granted"',
                     f"{a}.valid_from <= input.state.now", f"input.state.now {'<=' if self.naive else '<'} {a}.valid_until"]   # NAIVE-3: inclusive expiry
            if "subject" in n["bind"]: conds.append(f"{a}.subject == input.action.subject")
            if "resource" in n["bind"]: conds.append(f"{a}.resource == input.action.resource")
            return self._def(["; ".join(conds)])
        raise ValueError(f"'{op}' is not a predicate")

    def compile(self) -> str:
        rules = []
        for r in self.policy["rules"]:
            calls = [f"{self.pred(c)}(null)" for c in r["conditions"]]
            head = "forbid" if r["effect"] == "forbid" else "permit"
            body = "; ".join([f"input.action.type == {json.dumps(r['action'])}"] + calls)
            rules.append(f"# rule {r['id']} ({r['effect']})\n{head} if {{\n\t{body}\n}}")
        out = [f"package {self.package}", "", "import rego.v1", "",
               f"# generated by AXIOM opa_adapter from policy {self.policy.get('policy_id')}", "",
               "default forbid := false", "default permit := false", 'default decision := "DENY"', "",
               'decision := "ALLOW" if {\n\tpermit\n\tnot forbid\n}', ""]
        out += rules + [""] + self.funcs
        return "\n".join(out) + "\n"

def package_for(checksum: str) -> str:
    return "axiom.p" + checksum[:24]

def compile_policy(policy: dict, checksum: str | None = None, naive: bool = False) -> str:
    cs = checksum or hashlib.sha256(json.dumps(policy, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return RegoCompiler(policy, package_for(cs), naive).compile()

# ===================================================================================== OPA server
def find_opa(explicit: str | None) -> str:
    for c in (explicit, os.environ.get("OPA_PATH"), str(HERE / "bin" / ("opa.exe" if platform.system() == "Windows" else "opa"))):
        if c and Path(c).is_file(): return c
    w = shutil.which("opa")
    if w: return w
    raise SystemExit("opa binary not found: run  python adapters_example/get_opa.py  or set OPA_PATH")

def _linux_die_with_parent():                     # runs in the child before exec
    import ctypes, signal
    ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)    # PR_SET_PDEATHSIG

def _windows_kill_on_close_job(proc: subprocess.Popen):
    """Put the child in a Job Object that the OS terminates when this process exits, even if it is killed outright
    (TerminateProcess skips `finally` blocks, which used to leave orphaned opa servers behind)."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]
    class EXTENDED(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", ctypes.c_ulonglong * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
    job = k32.CreateJobObjectW(None, None)
    if not job: return None
    info = EXTENDED(); info.BasicLimitInformation.LimitFlags = 0x2000      # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    ok = k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) and k32.AssignProcessToJobObject(job, int(proc._handle))
    return job if ok else None                      # the handle must stay open for as long as this process lives

class OpaServer:
    """Runs `opa run --server` on a free loopback port and talks to its REST API over one keep-alive connection.
    The opa process is tied to this one: it is terminated when the adapter exits, however the adapter is stopped."""
    def __init__(self, binary: str, naive: bool = False):
        self.naive = naive
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]; s.close()
        extra = {"preexec_fn": _linux_die_with_parent} if platform.system() == "Linux" else {}
        self.proc = subprocess.Popen([binary, "run", "--server", "--addr", f"127.0.0.1:{self.port}", "--log-level", "error"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **extra)
        self._job = _windows_kill_on_close_job(self.proc) if os.name == "nt" else None
        import atexit; atexit.register(self.close)
        self.lock = threading.Lock(); self.conn: http.client.HTTPConnection | None = None
        self.loaded: set[str] = set()
        for _ in range(100):
            try:
                st, _ = self._call("GET", "/health", None)
                if st == 200: break
            except OSError:
                pass
            if self.proc.poll() is not None: raise SystemExit(f"opa exited: {self.proc.stderr.read().decode(errors='replace')[:500]}")
            time.sleep(0.1)
        else:
            raise SystemExit("opa server did not become healthy")
        _, body = self._call("GET", "/v1/data/system/version", None)
        self.version = (json.loads(body).get("result") or {}).get("version", "unknown") if body else "unknown"

    def _call(self, method: str, path: str, body: bytes | None, ctype: str = "application/json"):
        with self.lock:
            for attempt in (0, 1):
                try:
                    if self.conn is None: self.conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
                    self.conn.request(method, path, body=body, headers={"Content-Type": ctype} if body is not None else {})
                    r = self.conn.getresponse(); return r.status, r.read()
                except (OSError, http.client.HTTPException):
                    if self.conn: self.conn.close()
                    self.conn = None
                    if attempt: raise

    def ensure_policy(self, policy: dict, checksum: str) -> str:
        pkg = package_for(checksum)
        if checksum not in self.loaded:
            rego = compile_policy(policy, checksum, self.naive)
            st, body = self._call("PUT", f"/v1/policies/{pkg.replace('.', '_')}", rego.encode(), "text/plain")
            if st != 200: raise RuntimeError(f"OPA rejected the generated Rego (HTTP {st}): {body.decode(errors='replace')[:300]}")
            self.loaded.add(checksum)
        return pkg

    def decide(self, policy: dict, checksum: str, state: dict, action: dict) -> str:
        pkg = self.ensure_policy(policy, checksum)
        st, body = self._call("POST", "/v1/data/" + pkg.replace(".", "/") + "/decision", json.dumps({"input": {"state": state, "action": action}}).encode())
        if st != 200: raise RuntimeError(f"OPA evaluation failed (HTTP {st}): {body.decode(errors='replace')[:300]}")
        res = json.loads(body).get("result")
        if res not in ("ALLOW", "DENY"): raise RuntimeError(f"OPA returned an undefined or unexpected decision: {res!r}")
        return res

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(5)
            except subprocess.TimeoutExpired: self.proc.kill()

# ===================================================================================== protocol
ARGS = None
OPA: OpaServer | None = None
POLICIES: dict[str, dict] = {}

def manifest() -> dict:
    return {"protocol_version": PROTOCOL, "name": ARGS.name, "version": f"1.0.0+opa.{OPA.version}" + ("-naive" if OPA.naive else ""), "ir_versions": ["1.0"], "unsupported_ops": [],
            "deterministic": True, "side_effects": "none", "policy_binding": ARGS.binding,
            "description": f"IR translated to Rego ({'naive hand-written style, known mistakes' if OPA.naive else 'per IR_SPEC'}) and evaluated by Open Policy Agent {OPA.version}"}

def policy_checksum(policy: dict) -> str:
    return hashlib.sha256(json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def handle_load(req: dict) -> dict:
    POLICIES[req["policy_checksum"]] = req["policy"]
    try:
        OPA.ensure_policy(req["policy"], policy_checksum(req["policy"]))
    except Exception as e:
        return {"protocol_version": PROTOCOL, "loaded": False, "policy_checksum": req["policy_checksum"], "error": str(e)[:200]}
    return {"protocol_version": PROTOCOL, "loaded": True, "policy_checksum": req["policy_checksum"]}

def handle_evaluate(req: dict) -> dict:
    try:
        policy = req.get("policy") or POLICIES[req["policy_checksum"]]
        # key the compiled module by our own hash of the policy actually received, never by a value we were told
        out = OPA.decide(policy, policy_checksum(policy), req["state"], req["action"])
        return {"protocol_version": PROTOCOL, "request_id": req["request_id"], "outcome": out}
    except Exception as e:
        return {"protocol_version": PROTOCOL, "request_id": req.get("request_id", ""), "outcome": "ERROR", "error": {"kind": "INTERNAL", "message": str(e)[:200]}}

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        self._send(manifest()) if self.path == "/manifest" else self._send({}, 404)
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/load": self._send(handle_load(req))
        elif self.path == "/evaluate": self._send(handle_evaluate(req))
        else: self._send({}, 404)

def serve_stdio():
    for line in sys.stdin:
        req = json.loads(line); cmd = req.get("cmd")
        out = manifest() if cmd == "manifest" else handle_load(req) if cmd == "load" else handle_evaluate(req)
        sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()

def main():
    global ARGS, OPA
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--transport", choices=["http", "stdio"], default="http"); ap.add_argument("--port", type=int, default=9200)
    ap.add_argument("--name", default="opa"); ap.add_argument("--opa", help="path to the opa binary")
    ap.add_argument("--binding", choices=["per_request", "load_then_evaluate"], default="per_request")
    ap.add_argument("--translation", choices=["spec", "naive"], default="spec",
                    help="'naive' reproduces three common hand-written Rego mistakes (see module docstring) to demonstrate detection")
    ap.add_argument("--emit-rego", metavar="POLICY_JSON", help="print the Rego for a policy file and exit (no OPA needed)")
    ARGS = ap.parse_args()
    if ARGS.emit_rego:
        sys.stdout.write(compile_policy(json.loads(Path(ARGS.emit_rego).read_text(encoding="utf-8")), naive=ARGS.translation == "naive")); return
    if os.name != "nt":                              # a plain `kill` should still run the cleanup below
        import signal; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    srv = None
    if ARGS.transport == "http":
        # bind our own port BEFORE starting opa: opa's port is picked from the free ports, and must never be ours.
        # threaded: with HTTP/1.1 keep-alive a single-threaded server would let one idle client block all others.
        srv = ThreadingHTTPServer(("127.0.0.1", ARGS.port), H); srv.daemon_threads = True
    OPA = OpaServer(find_opa(ARGS.opa), ARGS.translation == "naive")
    try:
        if srv is None: serve_stdio()
        else:
            print(f"opa adapter (OPA {OPA.version}, opa pid {OPA.proc.pid}) on http://127.0.0.1:{ARGS.port}", file=sys.stderr, flush=True)
            srv.serve_forever()
    finally:
        OPA.close()

if __name__ == "__main__":
    main()
