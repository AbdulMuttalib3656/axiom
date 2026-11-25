import json, time
import pytest
from conftest import ROOT, load_policy

def mk(api, pid="transfer-v1", adapters=("ref_vm", "ref_sql"), **kw):
    p, v = api.policy_version(pid)
    body = {"name": "run", "policy_version_id": v["id"], "adapter_ids": [api.adapter(a)["id"] for a in adapters], "strategy": "boundary", "seed": 7, "case_budget": 300,
            "minimization": {"enabled": False}}
    body.update(kw)
    return p, v, api.ok("POST", "/experiments", json=body)

def test_equivalent_implementations_never_diverge(api):
    _, _, e = mk(api, adapters=("ref_vm", "ref_sql", "equiv.v1_reorder", "equiv.v4_demorgan", "equiv.v5_combined"), case_budget=800, strategy="boundary_mr")
    assert e["status"] == "queued" and len(e["adapters"]) == 5
    api.ok("POST", f"/experiments/{e['id']}/run"); p = api.wait(e["id"]); assert p["status"] == "completed" and p["done"] == 800 and p["divergences"] == 0
    cmp = api.ok("GET", f"/experiments/{e['id']}/comparison"); assert all(v["diverge"] == 0 and v["error"] == 0 and v["agree"] == 800 for v in cmp["vs_oracle"])
    assert api.ok("GET", f"/findings?experiment_id={e['id']}")["items"] == []
    origins = {c["origin"] for c in api.ok("GET", f"/experiments/{e['id']}/cases?limit=500")["items"]}; assert origins == {"boundary", "metamorphic"}

def test_seeded_fault_is_found_minimized_and_reproduced(api):
    _, _, e = mk(api, adapters=("ref_vm", "fault.transfer.T1.02"), case_budget=500, minimization={"enabled": True, "strict_direction": True, "policy_shrink": False, "max_evals": 2000, "max_seconds": 10})
    api.ok("POST", f"/experiments/{e['id']}/run"); p = api.wait(e["id"]); assert p["status"] == "completed" and p["divergences"] > 0
    fs = api.ok("GET", f"/findings?experiment_id={e['id']}&class=semantic_divergence&limit=500")["items"]
    assert fs and all(f["adapter_name"] == "fault.transfer.T1.02" and f["direction"] == "over_restrictive" for f in fs)
    wf = api.ok("GET", f"/findings?experiment_id={e['id']}&has_witness=true")["items"]; assert wf
    fd = api.ok("GET", f"/findings/{wf[0]['id']}"); assert fd["witnesses"] and fd["case"]["oracle_trace"]["decision"] == fd["case"]["oracle_outcome"]
    w = api.ok("GET", f"/witnesses/{fd['witnesses'][0]['id']}")
    assert w["reproduction_status"] == "reproduced" and w["size_after"] <= w["size_before"] and w["oracle_outcome"] != w["adapter_outcome"] and w["minimality"] in ("one_minimal", "budget_exhausted")
    assert w["changes"] and w["oracle_trace"]["decision"] == w["oracle_outcome"]
    r = api.ok("POST", f"/witnesses/{w['id']}/reproduce"); assert r["reproduction_status"] == "reproduced"
    # minimizing again with the same options is idempotent; a different config creates a second witness
    again = api.ok("POST", f"/findings/{wf[0]['id']}/minimize", json={"strict_direction": True, "policy_shrink": False, "max_evals": 2000, "max_seconds": 10}); assert again["id"] == w["id"]
    pol = api.ok("POST", f"/findings/{wf[0]['id']}/minimize", json={"policy_shrink": True}); assert pol["id"] != w["id"] and pol["has_policy_reduction"] in (True, False)
    cases = api.ok("GET", f"/experiments/{e['id']}/cases?diverges=true&has_witness=true"); assert cases["items"] and cases["items"][0]["has_witness"]
    assert api.ok("GET", f"/cases/{cases['items'][0]['id']}")["findings"]

def test_minimized_witness_still_diverges_by_replay(api):
    """Independent replay: re-run the minimized case through oracle and adapter outside the minimizer."""
    from axiom.engine.service import ORACLE
    from axiom.adapters.builtin import all_builtins
    from axiom.ir.canonical import checksum
    _, _, e = mk(api, adapters=("ref_vm", "fault.transfer.T2.01"), case_budget=1500, minimization={"enabled": True})
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"])
    f = api.ok("GET", f"/findings?experiment_id={e['id']}&has_witness=true")["items"]; assert f
    w = api.ok("GET", f"/witnesses/{api.ok('GET', '/findings/' + f[0]['id'])['witnesses'][0]['id']}")
    pol = load_policy("transfer-v1"); ad = all_builtins()["fault.transfer.T2.01"]
    s, a = w["minimized"]["state"], w["minimized"]["action"]
    assert ORACLE.evaluate(pol, s, a) != ad.evaluate(pol, checksum(pol), s, a).outcome

def test_experiment_reproducibility(api):
    _, _, e = mk(api, adapters=("ref_vm", "fault.transfer.T3.03"), case_budget=400, strategy="boundary_mr")
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"])
    r = api.ok("POST", f"/experiments/{e['id']}/reproduce"); assert r["reproduces_experiment_id"] == e["id"] and r["status"] == "queued" and r["seed"] == e["seed"]
    api.ok("POST", f"/experiments/{r['id']}/run"); api.wait(r["id"])
    done = api.ok("GET", f"/experiments/{r['id']}"); assert done["reproduction"] == {"identical": True, "differing_cases": 0}
    # a different seed produces different cases
    _, _, e2 = mk(api, adapters=("ref_vm",), case_budget=50, seed=8); api.ok("POST", f"/experiments/{e2['id']}/run"); api.wait(e2["id"])
    a = [c["case_seed"] for c in api.ok("GET", f"/experiments/{e['id']}/cases?limit=20")["items"]]; b = [c["case_seed"] for c in api.ok("GET", f"/experiments/{e2['id']}/cases?limit=20")["items"]]
    assert a != b

def test_progress_cancel_and_delete(api):
    _, _, e = mk(api, adapters=("ref_sql", "fault.transfer.T3.01"), case_budget=100000)
    api.ok("POST", f"/experiments/{e['id']}/run")
    assert api.c.post("/api/v1/experiments", json={"name": "x"}).status_code == 422
    time.sleep(0.6); pr = api.ok("GET", f"/experiments/{e['id']}/progress"); assert pr["status"] == "running" and pr["total"] == 100000 and pr["done"] > 0
    assert api.c.post(f"/api/v1/experiments/{e['id']}/run").status_code == 409
    assert api.c.delete(f"/api/v1/experiments/{e['id']}").status_code == 409
    api.ok("POST", f"/experiments/{e['id']}/cancel"); p = api.wait(e["id"]); assert p["status"] == "cancelled"
    assert api.ok("GET", f"/experiments/{e['id']}")["partial"] is True
    api.ok("DELETE", f"/experiments/{e['id']}"); assert api.c.get(f"/api/v1/experiments/{e['id']}").status_code == 404

def test_limits_and_compatibility(api):
    p, v = api.policy_version("transfer-v1"); vm = api.adapter("ref_vm")["id"]
    base = {"name": "x", "policy_version_id": v["id"], "adapter_ids": [vm], "strategy": "random", "seed": 1, "case_budget": 10}
    assert api.c.post("/api/v1/experiments", json={**base, "case_budget": 100001}).status_code == 422
    r = api.c.post("/api/v1/experiments", json={**base, "adapter_ids": [api.adapter("fault.deploy.T1.01")["id"]]}); assert r.status_code == 422 and "defined for policy" in r.json()["error"]["message"]
    assert api.c.post("/api/v1/experiments", json={**base, "adapter_ids": [vm, vm]}).status_code == 422
    assert api.c.post("/api/v1/experiments", json={**base, "adapter_ids": [vm] * 6}).status_code == 422
    assert api.c.post("/api/v1/experiments", json={**base, "seed": -1}).status_code == 422
    sc = {"state": {"now": 5, "facts": {}, "history": [], "approvals": []}, "action": {"type": "transfer", "subject": "a", "resource": "r", "params": {"amount": 1}}}
    r = api.c.post("/api/v1/experiments", json={**base, "supplied_scenarios": [sc]}); assert r.status_code == 422                      # facts missing
    api.ok("PATCH", f"/adapters/{vm}", json={"enabled": False}); assert api.c.post("/api/v1/experiments", json=base).status_code == 422
    api.ok("PATCH", f"/adapters/{vm}", json={"enabled": True})

def test_supplied_scenarios_are_run(api):
    vec = json.load(open(ROOT / "conformance" / "transfer-v1.vectors.json"))["vectors"]
    _, _, e = mk(api, adapters=("ref_vm", "ref_sql"), case_budget=5, supplied_scenarios=[{"label": v["id"], "state": v["state"], "action": v["action"]} for v in vec[:3]])
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"])
    cs = api.ok("GET", f"/experiments/{e['id']}/cases?sort=ordinal:asc")["items"]
    assert [c["origin"] for c in cs[:3]] == ["supplied"] * 3 and [c["oracle_outcome"] for c in cs[:3]] == [v["expected"] for v in vec[:3]] and len(cs) == 5

def test_metrics_states_and_reports(api):
    _, _, e = mk(api, adapters=("ref_vm", "fault.transfer.T1.02"), case_budget=200)
    m0 = {m["key"]: m for m in api.ok("GET", f"/experiments/{e['id']}/metrics")["items"]}
    assert m0["cases_total"]["status"] == "configured" and m0["boundary_coverage"]["status"] == "not_measured"
    assert api.c.post(f"/api/v1/experiments/{e['id']}/reports", json={"format": "md"}).status_code == 409                                 # not finished
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"])
    m = {x["key"]: x for x in api.ok("GET", f"/experiments/{e['id']}/metrics")["items"]}
    assert m["cases_total"]["status"] == "measured" and m["cases_total"]["value"] == 200 and m["differing_cases"]["value"] > 0 and m["mean_minimization_ratio"]["status"] == "not_measured"
    for fmt, ctype in (("json", "application/json"), ("md", "text/markdown"), ("html", "text/html")):
        r = api.ok("POST", f"/experiments/{e['id']}/reports", json={"format": fmt}); d = api.c.get(f"/api/v1/reports/{r['id']}/download")
        assert d.status_code == 200 and d.headers["content-type"].startswith(ctype) and len(d.content) == r["size_bytes"]
    assert len(api.ok("GET", f"/experiments/{e['id']}/reports")["items"]) == 3
    html = d.text; assert "<script" not in html.lower()

def test_stale_running_experiment_is_recovered_on_restart(tmp_path):
    from fastapi.testclient import TestClient
    from axiom.api.app import create_app
    from axiom.db.database import Database
    dbp = tmp_path / "r.db"
    app = create_app(dbp, testing=True)
    with TestClient(app, base_url="http://testserver") as c:
        from conftest import Api
        a = Api(c); _, _, e = mk(a)
        app.state.axiom.db.x("UPDATE experiments SET status='running' WHERE id=?", (e["id"],))
    app2 = create_app(dbp, testing=True)
    with TestClient(app2, base_url="http://testserver") as c2:
        got = c2.get(f"/api/v1/experiments/{e['id']}").json(); assert got["status"] == "failed" and got["error"] == "interrupted" and got["partial"] is True

def test_database_integrity(client):
    db = client.app_state.db
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError): db.x("INSERT INTO policy_versions VALUES ('v','nope',1,'{}','1.0','c',1,'[]',NULL,'t')")
    with pytest.raises(sqlite3.IntegrityError): db.x("INSERT INTO policies VALUES ('a','n','','t','t')"); db.x("INSERT INTO policies VALUES ('b','N','','t','t')")
    with pytest.raises(sqlite3.IntegrityError): db.x("INSERT INTO adapters(id,name,version,kind,category,enabled,description,config_json,created_at) VALUES ('x','n','1','alien','external',1,'','{}','t')")
    assert db.schema_version() == 1 and db.one("PRAGMA foreign_keys")[0] == 1

def test_overview_reflects_real_data(api):
    _, _, e = mk(api, adapters=("ref_vm", "fault.transfer.T1.02"), case_budget=200, minimization={"enabled": True})
    api.ok("POST", f"/experiments/{e['id']}/run"); api.wait(e["id"])
    o = api.ok("GET", "/overview")
    assert o["counts"]["experiments"]["completed"] == 1 and o["counts"]["findings"]["semantic_divergence"] > 0 and o["counts"]["witnesses"] >= 1
    assert o["recent_experiments"][0]["counts"]["cases"] == 200 and o["recent_findings"]
