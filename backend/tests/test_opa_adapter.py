"""OPA/Rego adapter (adapters_example/opa_adapter.py): a heterogeneous implementation evaluated by Open Policy Agent.

The live tests need the opa binary (python adapters_example/get_opa.py, or OPA_PATH) and are skipped without it.
The translation tests run everywhere.
"""
import importlib.util, json, socket, subprocess, sys, time
import pytest
from conftest import ROOT, load_policy

ADAPTER = ROOT / "adapters_example" / "opa_adapter.py"
spec = importlib.util.spec_from_file_location("opa_adapter", ADAPTER); opa_adapter = importlib.util.module_from_spec(spec); spec.loader.exec_module(opa_adapter)

def _opa_or_none():
    try: return opa_adapter.find_opa(None)
    except SystemExit: return None
OPA = _opa_or_none()
needs_opa = pytest.mark.skipif(OPA is None, reason="opa binary not installed (python adapters_example/get_opa.py)")
POLICIES = ["transfer-v1", "data-access-v1", "deploy-v1", "absence-v1", "read-small-v1"]

# ------------------------------------------------------------------ translation (no OPA needed)
def test_naive_translation_contains_the_documented_mistakes():
    t = opa_adapter.compile_policy(load_policy("transfer-v1"), naive=True)
    assert "sum({" in t and "input.state.now <= ap" in t
    assert "not input.state.facts" in opa_adapter.compile_policy(load_policy("absence-v1"), naive=True)

@pytest.mark.parametrize("pid", POLICIES)
def test_every_example_policy_translates(pid):
    rego = opa_adapter.compile_policy(load_policy(pid), "ab" * 32)
    assert rego.startswith("package axiom.pabab") and "import rego.v1" in rego and 'default decision := "DENY"' in rego
    assert "{x" not in rego.replace(" ", "")          # aggregates must be array comprehensions, never sets (sets merge identical events)

def test_unknown_op_is_rejected_not_guessed():
    pol = load_policy("transfer-v1"); pol["rules"][0]["conditions"] = [{"op": "regex", "args": []}]
    with pytest.raises(ValueError): opa_adapter.compile_policy(pol)

# ------------------------------------------------------------------ live: real OPA through AXIOM
def _start(*extra):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    pr = subprocess.Popen([sys.executable, str(ADAPTER), "--transport", "http", "--port", str(port), "--opa", OPA, *extra], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(150):
        try: socket.create_connection(("127.0.0.1", port), 0.2).close(); break
        except OSError:
            if pr.poll() is not None: pytest.fail("opa adapter exited: " + pr.stderr.read().decode(errors="replace")[:500])
            time.sleep(0.1)
    return port, pr

@pytest.fixture()
def opa_port():
    port, pr = _start(); yield port; pr.kill()

@pytest.fixture()
def naive_opa_port():
    port, pr = _start("--translation", "naive"); yield port; pr.kill()

@needs_opa
def test_opa_passes_all_conformance_vectors(api, opa_port):
    a = api.ok("POST", "/adapters", json={"name": "opa", "kind": "http", "config": {"endpoint": f"http://127.0.0.1:{opa_port}", "timeout_ms": 5000}})
    chk = api.ok("POST", f"/adapters/{a['id']}/check")
    assert chk["conformance"]["total"] == 88
    assert chk["conformance"]["passed"] == 88, json.dumps(chk["conformance"]["failures"][:5], indent=1)

@needs_opa
@pytest.mark.parametrize("pid", ["transfer-v1", "data-access-v1", "deploy-v1"])
def test_opa_agrees_with_oracle_on_boundary_cases(api, opa_port, pid):
    a = api.ok("POST", "/adapters", json={"name": f"opa-{pid}", "kind": "http", "config": {"endpoint": f"http://127.0.0.1:{opa_port}", "timeout_ms": 5000}})
    p, v = api.policy_version(pid)
    e = api.ok("POST", "/experiments", json={"name": "opa", "policy_version_id": v["id"], "adapter_ids": [a["id"]], "strategy": "boundary_mr", "seed": 7, "case_budget": 1500, "minimization": {"enabled": True}})
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"], 600)
    done = api.ok("GET", f"/experiments/{e['id']}")
    assert done["status"] == "completed" and done["counts"]["adapter_errors"] == 0
    if done["counts"]["divergences"]:
        f = api.ok("GET", f"/findings?experiment_id={e['id']}&class=semantic_divergence&has_witness=true&limit=1")["items"]
        w = api.ok("GET", f"/witnesses/{api.ok('GET', '/findings/' + f[0]['id'])['witnesses'][0]['id']}") if f else None
        pytest.fail(f"OPA diverges from the oracle on {pid}: {done['counts']['divergences']} cases; witness: {json.dumps(w and w['minimized'])[:1500]}")

@needs_opa
def test_naive_rego_is_caught_and_minimized(api, naive_opa_port):
    """Real OPA, plausible hand-written Rego: AXIOM must find the divergence and reduce it to a reproducible witness."""
    a = api.ok("POST", "/adapters", json={"name": "opa-naive", "kind": "http", "config": {"endpoint": f"http://127.0.0.1:{naive_opa_port}", "timeout_ms": 5000}})
    assert api.ok("POST", f"/adapters/{a['id']}/check")["health"] == "degraded"
    p, v = api.policy_version("transfer-v1")
    e = api.ok("POST", "/experiments", json={"name": "naive", "policy_version_id": v["id"], "adapter_ids": [a["id"]], "strategy": "boundary", "seed": 7, "case_budget": 1000, "minimization": {"enabled": True}})
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"], 600)
    done = api.ok("GET", f"/experiments/{e['id']}")
    assert done["counts"]["divergences"] > 0 and done["counts"]["witnesses"] >= 1
    f = api.ok("GET", f"/findings?experiment_id={e['id']}&class=semantic_divergence&has_witness=true&limit=1")["items"][0]
    w = api.ok("GET", f"/witnesses/{api.ok('GET', '/findings/' + f['id'])['witnesses'][0]['id']}")
    assert w["reproduction_status"] == "reproduced" and w["size_after"] < w["size_before"]

def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        k32 = ctypes.WinDLL("kernel32"); h = k32.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
        if not h: return False
        code = ctypes.c_ulong(); k32.GetExitCodeProcess(h, ctypes.byref(code)); k32.CloseHandle(h)
        return code.value == 259                                                       # STILL_ACTIVE
    import os
    try: os.kill(pid, 0); return True
    except OSError: return False

@needs_opa
def test_opa_child_does_not_outlive_a_killed_adapter():
    """kill() skips the adapter's cleanup; the OS must still take the opa server down with it (no orphaned servers)."""
    port, pr = _start()
    line = pr.stderr.readline().decode(errors="replace")
    import re as _re; m = _re.search(r"opa pid (\d+)", line); assert m, line
    opa_pid = int(m.group(1)); assert _alive(opa_pid)
    pr.kill(); pr.wait(10)
    for _ in range(50):
        if not _alive(opa_pid): break
        time.sleep(0.1)
    assert not _alive(opa_pid), f"opa server {opa_pid} outlived its adapter"
