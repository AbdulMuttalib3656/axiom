"""Security regression tests (docs/11_SECURITY.md)."""
import json, logging, re
import pytest
from axiom.logging_setup import JsonFormatter
from conftest import ROOT, load_policy

def test_deeply_nested_json_body_is_rejected_not_crashing(client):
    body = "[" * 100000 + "]" * 100000
    r = client.post("/api/v1/policies/validate", content='{"ir": ' + body + '}', headers={"content-type": "application/json"})
    assert r.status_code in (400, 422) and r.json()["error"]["code"] in ("bad_request", "limit_exceeded", "validation_error")
    assert client.get("/api/v1/health").status_code == 200

def test_policy_bomb_nested_expression_is_rejected(api):
    p = load_policy("read-small-v1"); node = {"op": "lit", "value": True}
    for _ in range(300): node = {"op": "not", "args": [node]}
    p["rules"][0]["conditions"] = [node]
    r = api.c.post("/api/v1/policies/validate", json={"ir": p}); assert r.status_code == 200 and not r.json()["valid"]
    wide = load_policy("read-small-v1"); wide["rules"][0]["conditions"] = [{"op": "lit", "value": True}] * 5000
    assert not api.c.post("/api/v1/policies/validate", json={"ir": wide}).json()["valid"]

def test_unsafe_yaml_tags_in_strings_are_inert(api):
    p = load_policy("read-small-v1"); p["description"] = "!!python/object/apply:os.system ['touch /tmp/axiom_yaml_marker']"
    assert api.c.post("/api/v1/policies/validate", json={"ir": p}).json()["valid"]
    assert not __import__("pathlib").Path("/tmp/axiom_yaml_marker").exists()
    # the server never parses YAML from requests
    assert api.c.post("/api/v1/policies/validate", content="ir: !!python/object/apply:os.system ['id']", headers={"content-type": "application/yaml"}).status_code == 415

@pytest.mark.parametrize("rid", ["../../etc/passwd", "..%2f..%2fetc%2fpasswd", "00000000-0000-0000-0000-000000000000", "%00", "a" * 500])
def test_report_download_path_traversal(client, rid):
    assert client.get(f"/api/v1/reports/{rid}/download").status_code == 404

def test_sql_injection_attempts_are_inert(api):
    api.ok("POST", "/policies", json={"name": "safe"})
    for q in ["' OR 1=1 --", "'; DROP TABLE policies; --", "%' UNION SELECT * FROM adapters --"]:
        assert api.ok("GET", "/policies", params={"q": q})["items"] == []
    assert len(api.ok("GET", "/policies")["items"]) == 1
    assert api.c.get("/api/v1/experiments", params={"policy_id": "x' OR '1'='1"}).status_code == 200

def test_no_cross_origin_resource_sharing_headers(client):
    r = client.get("/api/v1/health", headers={"origin": "http://evil.example"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}
    pre = client.options("/api/v1/policies", headers={"origin": "http://evil.example", "access-control-request-method": "POST", "host": "testserver"})
    assert "access-control-allow-origin" not in {k.lower() for k in pre.headers}

def test_log_formatter_redacts_secrets():
    rec = logging.LogRecord("t", logging.INFO, "", 0, "key gsk_" + "A" * 30 + " header Authorization: Bearer abcdefgh12345678", (), None)
    out = JsonFormatter().format(rec); assert "gsk_" not in out and "abcdefgh12345678" not in out and "[redacted]" in out

def test_request_logs_do_not_contain_bodies(client, capsys):
    client.post("/api/v1/policies", json={"name": "visible-in-db-only", "description": "super-secret-description-text"})
    err = capsys.readouterr().err
    assert "super-secret-description-text" not in err

def test_errors_do_not_leak_internals(client):
    for r in (client.get("/api/v1/policies/not-a-uuid"), client.post("/api/v1/policies", content="{", headers={"content-type": "application/json"}), client.get("/api/v1/nope")):
        t = r.text; assert "Traceback" not in t and "/home/" not in t and ".py" not in t

def test_repository_has_no_secrets():
    pat = re.compile(r"(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
    skip = {"node_modules", ".venv", "dist", "__pycache__", ".hypothesis", "data", ".git", "bin"}
    for f in ROOT.rglob("*"):
        if f.is_file() and not (set(f.relative_to(ROOT).parts) & skip) and f.suffix in {".py", ".md", ".json", ".yaml", ".yml", ".ts", ".tsx", ".txt", ".ps1", ".sh", ".css", ".html", ""}:
            assert not pat.search(f.read_text(errors="ignore")), f
    env = [l for l in (ROOT / ".env.example").read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert "GROQ_API_KEY=YOUR_GROQ_API_KEY_HERE" in env
    for line in env:                                     # every entry ships empty or as an obvious placeholder, never a value
        key, _, value = line.partition("=")
        assert value == "" or re.fullmatch(r"YOUR_[A-Z_]+_HERE", value), line
    assert not (ROOT / ".env").exists()

def test_experiment_size_limits_enforced_by_api(api):
    p, v = api.policy_version(); vm = api.adapter("ref_vm")["id"]
    big = {"name": "x", "policy_version_id": v["id"], "adapter_ids": [vm], "strategy": "random", "seed": 1, "case_budget": 10, "supplied_scenarios": [{"state": {"now": 1, "facts": {}, "history": [], "approvals": []}, "action": {"type": "t", "subject": "s", "resource": "r", "params": {}}}] * 1001}
    assert api.c.post("/api/v1/experiments", json=big).status_code == 422
    assert api.c.post("/api/v1/experiments", json={**big, "supplied_scenarios": [], "case_budget": 10**9}).status_code == 422
    assert api.c.post(f"/api/v1/findings/{'6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63'}/minimize", json={"max_evals": 10**7}).status_code in (404, 422)

def test_allowed_hosts_env_extends_host_allowlist(tmp_path, monkeypatch):
    """AXIOM_ALLOWED_HOSTS lets a container/LAN name through; anything else is still rejected."""
    from fastapi.testclient import TestClient
    from axiom.api.app import create_app
    monkeypatch.setenv("AXIOM_ALLOWED_HOSTS", "axiom.lan, 192.168.1.20")
    with TestClient(create_app(tmp_path / "h.db", testing=True)) as c:
        assert c.get("/api/v1/health", headers={"host": "axiom.lan:8000"}).status_code == 200
        assert c.get("/api/v1/health", headers={"host": "192.168.1.20:8000"}).status_code == 200
        assert c.get("/api/v1/health", headers={"host": "evil.example"}).status_code == 403
        r = c.post("/api/v1/policies", json={"name": "o"}, headers={"host": "axiom.lan:8000", "origin": "http://axiom.lan:8000"})
        assert r.status_code == 201, r.text

def test_basic_auth_protects_ui_and_api_but_not_health(tmp_path, monkeypatch):
    import base64
    from fastapi.testclient import TestClient
    from axiom.api.app import create_app
    monkeypatch.setenv("AXIOM_AUTH", "admin:correct-horse")
    good = {"authorization": "Basic " + base64.b64encode(b"admin:correct-horse").decode()}
    bad = {"authorization": "Basic " + base64.b64encode(b"admin:wrong-password").decode()}
    with TestClient(create_app(tmp_path / "a.db", testing=True)) as c:
        assert c.get("/api/v1/health").status_code == 200                      # probes stay open
        r = c.get("/api/v1/policies")
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Basic") and r.json()["error"]["code"] == "unauthorized"
        assert c.get("/api/v1/policies", headers=bad).status_code == 401
        assert c.get("/", headers={}).status_code == 401                        # the UI too
        assert c.get("/api/v1/policies", headers=good).status_code == 200
        assert c.post("/api/v1/policies", json={"name": "p"}, headers=good).status_code == 201

def test_unsafe_exposure_is_refused(monkeypatch):
    import pytest as _pytest
    from axiom.server import preflight
    monkeypatch.setenv("AXIOM_BIND", "0.0.0.0"); monkeypatch.delenv("AXIOM_AUTH", raising=False); monkeypatch.delenv("AXIOM_ALLOW_UNAUTHENTICATED", raising=False)
    with _pytest.raises(SystemExit): preflight()
    monkeypatch.setenv("AXIOM_AUTH", "admin:short")
    with _pytest.raises(SystemExit): preflight()                                 # weak password rejected
    monkeypatch.setenv("AXIOM_AUTH", "admin:correct-horse"); monkeypatch.setenv("AXIOM_ALLOWED_HOSTS", "axiom.example.com")
    assert preflight() == []

def test_security_headers_on_every_response(client):
    r = client.get("/api/v1/health")
    assert r.headers["x-frame-options"] == "DENY" and r.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"] and "script-src 'self'" in r.headers["content-security-policy"]
