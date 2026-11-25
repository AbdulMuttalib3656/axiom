import json, os, socket, subprocess, sys, time
from pathlib import Path
import pytest
from conftest import ROOT

EXAMPLE = ROOT / "adapters_example" / "example_adapter.py"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

@pytest.fixture()
def spawn():
    procs = []
    def run(*args):
        port = free_port()
        pr = subprocess.Popen([sys.executable, str(EXAMPLE), "--transport", "http", "--port", str(port), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(pr)
        for _ in range(60):
            try: socket.create_connection(("127.0.0.1", port), 0.2).close(); break
            except OSError: time.sleep(0.1)
        return port
    yield run
    for p in procs: p.kill()

def register(api, name, port, expect=201, **cfg):
    return api.c.post("/api/v1/adapters", json={"name": name, "kind": "http", "config": {"endpoint": f"http://127.0.0.1:{port}", **cfg}})

def run_experiment(api, adapter_ids, budget=60, **kw):
    p, v = api.policy_version("transfer-v1")
    e = api.ok("POST", "/experiments", json={"name": "ext", "policy_version_id": v["id"], "adapter_ids": adapter_ids, "strategy": "boundary", "seed": 3, "case_budget": budget, "minimization": {"enabled": False}, **kw})
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"], 90); return e

def test_register_check_and_use_correct_external_adapter(api, spawn):
    port = spawn("--name", "ext-ok")
    r = register(api, "ext-ok", port); assert r.status_code == 201, r.text
    a = r.json(); assert a["kind"] == "http" and a["category"] == "external" and a["capabilities"]["policy_binding"] == "per_request" and a["health"] == "unknown"
    chk = api.ok("POST", f"/adapters/{a['id']}/check"); assert chk["reachable"] and chk["manifest_valid"] and chk["conformance"]["total"] == 88 and chk["conformance"]["passed"] == 88 and chk["health"] == "healthy"
    assert api.ok("GET", f"/adapters/{a['id']}")["health"] == "healthy"
    e = run_experiment(api, [a["id"], api.adapter("ref_vm")["id"]], 200)
    done = api.ok("GET", f"/experiments/{e['id']}"); assert done["counts"]["divergences"] == 0 and done["counts"]["adapter_errors"] == 0
    rows = api.ok("GET", f"/experiments/{e['id']}/cases?limit=5")["items"]; assert all(len(c["results"]) == 2 for c in rows)

def test_external_defective_adapter_diverges_and_minimizes(api, spawn):
    port = spawn("--fault", "transfer.T1.02", "--name", "ext-bad"); a = register(api, "ext-bad", port).json()
    chk = api.ok("POST", f"/adapters/{a['id']}/check"); assert chk["health"] == "degraded" and chk["conformance"]["failures"]
    e = run_experiment(api, [a["id"]], 150, minimization={"enabled": True})
    done = api.ok("GET", f"/experiments/{e['id']}"); assert done["counts"]["divergences"] > 0 and done["counts"]["witnesses"] >= 1

def test_load_then_evaluate_binding(api, spawn):
    port = spawn("--binding", "load_then_evaluate", "--name", "ext-bound"); a = register(api, "ext-bound", port).json()
    assert a["capabilities"]["policy_binding"] == "load_then_evaluate"
    assert api.ok("POST", f"/adapters/{a['id']}/check")["conformance"]["passed"] == 88

@pytest.mark.parametrize("mode,kind", [("malformed", "PROTOCOL"), ("badid", "PROTOCOL"), ("oversize", "PROTOCOL"), ("slow", "TRANSPORT"), ("error", "INTERNAL")])
def test_misbehaving_adapter_yields_error_not_deny(api, spawn, mode, kind):
    port = spawn("--misbehave", mode, "--name", f"ext-{mode}"); a = register(api, f"ext-{mode}", port).json()
    e = run_experiment(api, [a["id"]], 12, per_call_timeout_ms=300)
    cases = api.ok("GET", f"/experiments/{e['id']}/cases?limit=50")["items"]
    outs = [r for c in cases for r in c["results"]]
    assert outs and all(r["outcome"] == "ERROR" and r["error_kind"] == kind for r in outs), outs[:2]
    done = api.ok("GET", f"/experiments/{e['id']}"); assert done["counts"]["adapter_errors"] == len(outs) and done["counts"]["divergences"] == 0
    assert all(f["class"] == "adapter_error" for f in api.ok("GET", f"/findings?experiment_id={e['id']}&limit=500")["items"])
    m = {x["key"]: x for x in api.ok("GET", f"/experiments/{e['id']}/metrics")["items"]}; assert m["adapter_errors"]["value"] == len(outs)

def test_crashing_adapter_is_error(api, spawn):
    port = spawn("--misbehave", "crash", "--name", "ext-crash"); a = register(api, "ext-crash", port).json()
    e = run_experiment(api, [a["id"]], 5, per_call_timeout_ms=500)
    outs = [r for c in api.ok("GET", f"/experiments/{e['id']}/cases")["items"] for r in c["results"]]; assert outs and all(r["outcome"] == "ERROR" and r["error_kind"] == "TRANSPORT" for r in outs)

def test_process_adapter_over_stdio(api):
    r = api.c.post("/api/v1/adapters", json={"name": "ext-proc", "kind": "process", "config": {"command": [sys.executable, "example_adapter.py", "--transport", "stdio", "--name", "ext-proc"]}})
    assert r.status_code == 201, r.text
    a = r.json(); assert a["kind"] == "process"
    assert api.ok("POST", f"/adapters/{a['id']}/check")["conformance"]["passed"] == 88
    e = run_experiment(api, [a["id"]], 80); assert api.ok("GET", f"/experiments/{e['id']}")["counts"]["adapter_errors"] == 0

def test_process_adapter_safety(api):
    c = api.c
    bad_cwd = c.post("/api/v1/adapters", json={"name": "p1", "kind": "process", "config": {"command": [sys.executable, "-c", "pass"], "working_dir": "/"}}); assert bad_cwd.status_code == 403
    esc = c.post("/api/v1/adapters", json={"name": "p2", "kind": "process", "config": {"command": [sys.executable, "-c", "pass"], "working_dir": str(ROOT / "adapters_example" / "..")}}); assert esc.status_code == 403
    assert c.post("/api/v1/adapters", json={"name": "p3", "kind": "process", "config": {"command": []}}).status_code == 422
    marker = Path("/tmp/axiom_shell_injection_marker"); marker.unlink(missing_ok=True)
    r = c.post("/api/v1/adapters", json={"name": "p4", "kind": "process", "config": {"command": ["echo", f"; touch {marker}; $(touch {marker})"]}})
    assert r.status_code in (502, 422) and not marker.exists()                       # argv is never interpreted by a shell; non-protocol output is rejected

@pytest.mark.parametrize("endpoint,code", [("http://169.254.169.254/latest", 403), ("http://evil.example:9", 403), ("http://10.0.0.5", 403), ("http://0.0.0.0:80", 403), ("ftp://127.0.0.1", 422), ("http://user:pw@127.0.0.1:1", 422), ("file:///etc/passwd", 422)])
def test_ssrf_registration_rejected(api, endpoint, code):
    r = api.c.post("/api/v1/adapters", json={"name": "ssrf", "kind": "http", "config": {"endpoint": endpoint}}); assert r.status_code == code, r.text

def test_allowlisted_name_still_checked_against_blocked_ranges(api, monkeypatch):
    monkeypatch.setenv("AXIOM_ADAPTER_ALLOWED_HOSTS", "169.254.169.254,metadata.internal")
    r = api.c.post("/api/v1/adapters", json={"name": "meta", "kind": "http", "config": {"endpoint": "http://169.254.169.254"}}); assert r.status_code == 403 and "blocked" in r.json()["error"]["message"]

def test_dns_rebinding_is_rechecked_each_run(api, spawn, monkeypatch):
    import socket as sk
    from axiom.adapters import remote
    port = spawn("--name", "rebind"); monkeypatch.setenv("AXIOM_ADAPTER_ALLOWED_HOSTS", "rebind.test")
    state = {"ip": "127.0.0.1"}; real = sk.getaddrinfo
    monkeypatch.setattr(remote.socket, "getaddrinfo", lambda host, p, *a, **k: [(2, 1, 6, "", (state["ip"], p))] if host == "rebind.test" else real(host, p, *a, **k))
    r = api.c.post("/api/v1/adapters", json={"name": "rebind", "kind": "http", "config": {"endpoint": f"http://rebind.test:{port}"}}); assert r.status_code == 201, r.text
    a = r.json(); state["ip"] = "169.254.169.254"                                   # DNS now points at the metadata range
    e = run_experiment(api, [a["id"]], 5, per_call_timeout_ms=300)
    outs = [x for c in api.ok("GET", f"/experiments/{e['id']}/cases")["items"] for x in c["results"]]; assert outs and all(x["outcome"] == "ERROR" and x["error_kind"] == "TRANSPORT" for x in outs)

def test_redirects_not_followed(spawn):
    from axiom.adapters.remote import HttpAdapter
    port = spawn(); ad = HttpAdapter("x", "1", {"endpoint": f"http://127.0.0.1:{port}"})
    doc, err = ad._request("GET", "/redirect", None); assert doc is None and err.error_kind == "PROTOCOL"

def test_token_variable_name_only_is_stored(api, spawn, monkeypatch):
    monkeypatch.setenv("AXIOM_TEST_TOKEN", "super-secret-token-value")
    port = spawn("--name", "tok"); a = register(api, "tok", port, auth_env_var="AXIOM_TEST_TOKEN").json()
    assert a["config"]["auth_env_var"] == "AXIOM_TEST_TOKEN" and "super-secret" not in json.dumps(a)
    raw = api.c.app_state.db.one("SELECT config_json FROM adapters WHERE id=?", (a["id"],))[0]; assert "super-secret" not in raw
    assert not (api.c.post("/api/v1/adapters", json={"name": "t2", "kind": "http", "config": {"endpoint": f"http://127.0.0.1:{port}", "auth_env_var": "lower case!"}}).status_code == 201)

def test_adapter_management_rules(api, spawn):
    port = spawn("--name", "mgmt"); a = register(api, "mgmt", port).json()
    assert register(api, "mgmt", port).status_code == 409
    b = api.adapter("ref_vm"); assert api.c.delete(f"/api/v1/adapters/{b['id']}").status_code == 409
    assert [x["name"] for x in api.ok("GET", "/adapters?kind=http")["items"]] == ["mgmt"]
    assert api.ok("PATCH", f"/adapters/{a['id']}", json={"enabled": False})["enabled"] is False
    assert all(x["enabled"] is False for x in api.ok("GET", "/adapters?enabled=false")["items"])
    api.ok("DELETE", f"/adapters/{a['id']}"); assert api.c.get(f"/api/v1/adapters/{a['id']}").status_code == 404
