import json, os, time
import pytest, yaml
from conftest import ROOT, load_policy

def test_health_config_provider(api):
    h = api.ok("GET", "/health"); assert h["status"] == "ok" and h["db"]["ok"] and h["worker"]["state"] == "idle"
    c = api.ok("GET", "/config"); assert c["limits"]["max_cases"] == 100000 and "127.0.0.1" in c["adapter_allowed_hosts"]
    assert api.ok("GET", "/providers/status") == {"groq": {"configured": False, "model": None}}

def test_overview_empty(api):
    o = api.ok("GET", "/overview")
    assert o["counts"]["policies"] == 0 and o["counts"]["experiments"]["running"] == 0 and o["recent_experiments"] == [] and o["recent_findings"] == []
    assert any(a["category"] == "reference" for a in o["adapters"])

def test_served_openapi_equals_contract(client):
    served = client.get("/api/v1/openapi.json").json()
    assert served == yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text())

def test_every_contract_operation_is_routed(client):
    spec = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text())
    routes = {(m, r.path) for r in client.app.routes if hasattr(r, "methods") for m in r.methods}
    for path, item in spec["paths"].items():
        for method in item: assert (method.upper(), "/api/v1" + path) in routes, (method, path)

def test_policy_crud_and_versions(api):
    p = api.ok("POST", "/policies", json={"name": "Transfer", "description": "d"})
    assert api.c.post("/api/v1/policies", json={"name": "transfer"}).status_code == 409           # case-insensitive unique
    assert api.ok("GET", f"/policies/{p['id']}")["version_count"] == 0
    ir = load_policy("transfer-v1")
    v1 = api.ok("POST", f"/policies/{p['id']}/versions", json={"ir": ir, "note": "first"}); assert v1["version"] == 1
    again = api.c.post(f"/api/v1/policies/{p['id']}/versions", json={"ir": ir}); assert again.status_code == 200 and again.json()["id"] == v1["id"]
    ir2 = json.loads(json.dumps(ir)); ir2["constants"]["daily_limit"] = 6000
    v2 = api.ok("POST", f"/policies/{p['id']}/versions", json={"ir": ir2}); assert v2["version"] == 2 and v2["checksum"] != v1["checksum"]
    vs = api.ok("GET", f"/policies/{p['id']}/versions"); assert [x["version"] for x in vs["items"]] == [2, 1]
    assert api.ok("GET", f"/policy-versions/{v1['id']}")["ir"] == ir
    assert api.ok("PATCH", f"/policies/{p['id']}", json={"description": "new"})["description"] == "new"
    api.ok("DELETE", f"/policies/{p['id']}"); assert api.c.get(f"/api/v1/policies/{p['id']}").status_code == 404

def test_policy_list_search_sort_paginate(api):
    for n in ["alpha", "beta", "gamma", "alphabet"]: api.ok("POST", "/policies", json={"name": n})
    r = api.ok("GET", "/policies?limit=2&sort=name:asc"); assert [x["name"] for x in r["items"]] == ["alpha", "alphabet"] and r["next_cursor"]
    r2 = api.ok("GET", f"/policies?limit=2&sort=name:asc&cursor={r['next_cursor']}"); assert [x["name"] for x in r2["items"]] == ["beta", "gamma"] and r2["next_cursor"] is None
    assert [x["name"] for x in api.ok("GET", "/policies?q=alph&sort=name:asc")["items"]] == ["alpha", "alphabet"]
    assert [x["name"] for x in api.ok("GET", "/policies?q=%25")["items"]] == []             # wildcard characters are escaped

@pytest.mark.parametrize("bad", ["name;DROP TABLE policies", "name:asc;--", "nope:asc", "name:sideways"])
def test_sort_is_allowlisted(api, bad):
    r = api.c.get("/api/v1/policies", params={"sort": bad}); assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"

def test_validation_errors_have_paths(api):
    p = api.ok("POST", "/policies", json={"name": "x"})
    bad = load_policy("transfer-v1"); bad["rules"][0]["conditions"][1]["args"][1] = {"op": "const", "name": "missing"}
    r = api.c.post(f"/api/v1/policies/{p['id']}/versions", json={"ir": bad}); body = r.json()
    assert r.status_code == 422 and body["error"]["code"] == "validation_error" and "rules[0].conditions[1]" in body["error"]["details"][0]["path"]
    v = api.ok("POST", "/policies/validate", json={"ir": bad}); assert v["valid"] is False and v["errors"]
    ok = api.ok("POST", "/policies/validate", json={"ir": load_policy("deploy-v1")}); assert ok["valid"] and ok["checksum"] and "seq" in ok["ops_used"]

def test_request_shape_errors(api):
    c = api.c
    assert c.post("/api/v1/policies", content="{", headers={"content-type": "application/json"}).status_code == 400
    assert c.post("/api/v1/policies", content="{}", headers={"content-type": "text/plain"}).status_code == 415
    r = c.post("/api/v1/policies", json={"name": ""}); assert r.status_code == 422 and r.json()["error"]["details"]
    assert c.get("/api/v1/policies?limit=0").status_code == 400 and c.get("/api/v1/policies?bogus=1").status_code == 400
    assert c.get("/api/v1/policies/not-a-uuid").status_code == 404
    assert c.get("/api/v1/nope").status_code == 404
    assert c.post("/api/v1/policies", content=b"x" * 1_100_000, headers={"content-type": "application/json"}).status_code == 422

def test_host_and_origin_checks(client):
    assert client.get("/api/v1/health", headers={"host": "evil.example"}).status_code == 403
    assert client.get("/api/v1/health", headers={"host": "localhost:8000"}).status_code == 200
    r = client.post("/api/v1/policies", json={"name": "o"}, headers={"origin": "http://evil.example"}); assert r.status_code == 403 and r.json()["error"]["code"] == "host_not_allowed"
    assert client.post("/api/v1/policies", json={"name": "o2"}, headers={"origin": "http://localhost:5173"}).status_code == 201

def test_optional_provider_endpoints_without_key(api):
    p, v = api.policy_version()
    for path, body in (("/ai/policy-draft", {"description": "A transfer needs approval above 500"}), ("/ai/scenario-candidates", {"policy_version_id": v["id"], "count": 3}),
                       ("/ai/explain-finding", {"finding_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63"})):
        r = api.c.post("/api/v1" + path, json=body); assert r.status_code == 503 and r.json()["error"]["code"] == "provider_not_configured", path

def test_provider_key_never_returned(api, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_" + "a" * 40)
    s = api.ok("GET", "/providers/status"); assert s["groq"]["configured"] is True and "gsk_" not in json.dumps(s)
    assert "gsk_" not in json.dumps(api.ok("GET", "/config")) and "gsk_" not in json.dumps(api.ok("GET", "/overview"))
    monkeypatch.setenv("GROQ_API_KEY", "YOUR_GROQ_API_KEY_HERE"); assert api.ok("GET", "/providers/status")["groq"]["configured"] is False

def test_evaluate_case_endpoint(api, vectors):
    p, v = api.policy_version(); vec = json.load(open(ROOT / "conformance" / "transfer-v1.vectors.json"))["vectors"][2]
    ids = [api.adapter(n)["id"] for n in ("ref_vm", "ref_sql", "fault.transfer.T1.04")]
    r = api.ok("POST", f"/policy-versions/{v['id']}/evaluate", json={"state": vec["state"], "action": vec["action"], "adapter_ids": ids})
    assert r["oracle"]["outcome"] == vec["expected"] == "ALLOW" and r["oracle"]["trace"]["applicable_rules"]
    assert [a["outcome"] for a in r["adapters"]][:2] == ["ALLOW", "ALLOW"] and all(a["diverges"] is False for a in r["adapters"][:2])
    bad = api.c.post(f"/api/v1/policy-versions/{v['id']}/evaluate", json={"state": {**vec["state"], "facts": {}}, "action": vec["action"]}); assert bad.status_code == 422

def test_xss_strings_are_data(api):
    p = api.ok("POST", "/policies", json={"name": "<img src=x onerror=alert(1)>", "description": "<script>alert(1)</script>"})
    got = api.ok("GET", f"/policies/{p['id']}"); assert got["name"] == "<img src=x onerror=alert(1)>"
    ir = load_policy("transfer-v1"); ir["name"] = "<b>x</b>"; ir["description"] = "!!python/object/apply:os.system ['id']"
    assert api.ok("POST", f"/policies/{p['id']}/versions", json={"ir": ir})["ir"]["description"].startswith("!!python")
