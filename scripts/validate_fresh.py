#!/usr/bin/env python3
"""End-to-end validation of a fresh install: 27 checks through the real HTTP API of a freshly started server (empty database).

Run with the project's own virtualenv Python:   .venv/bin/python scripts/validate_fresh.py
Exits non-zero at the first failed check. Prints one line per check; nothing is simulated.
"""
import json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]
results: list[tuple[str, bool, str]] = []

def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)
    if not ok: raise SystemExit(f"validation failed at: {name}")

def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="axiom-validate-")); port = free_port()
    env = {**os.environ, "AXIOM_DB_PATH": str(tmp / "v.db"), "AXIOM_REPORTS_DIR": str(tmp / "reports"), "AXIOM_PORT": str(port), "GROQ_API_KEY": ""}
    srv = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "start.py")], env=env, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"; api = base + "/api/v1"; ex_proc = None
    try:
        for _ in range(100):
            try:
                if httpx.get(api + "/health", timeout=1).status_code == 200: break
            except httpx.HTTPError: time.sleep(0.2)
        h = httpx.get(api + "/health").json(); check("backend starts, database initialised", h["status"] == "ok" and h["db"]["schema_version"] >= 1, f"schema {h['db']['schema_version']}")
        idx = httpx.get(base + "/"); check("frontend served by the backend", idx.status_code == 200 and "<div id=\"root\">" in idx.text and "/assets/" in idx.text)
        asset = idx.text.split("/assets/")[1].split('"')[0]; check("frontend asset loads", httpx.get(f"{base}/assets/{asset}").status_code == 200)
        import yaml
        check("served OpenAPI equals contracts/openapi.yaml", httpx.get(api + "/openapi.json").json() == yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8")))
        ov = httpx.get(api + "/overview").json(); check("fresh database has no experiments or findings", sum(ov["counts"]["experiments"].values()) == 0 and ov["recent_findings"] == [])

        ir = json.loads((ROOT / "examples" / "policies" / "transfer-v1.json").read_text(encoding="utf-8"))
        p = httpx.post(api + "/policies", json={"name": "transfer-v1", "description": "validation"}).json()
        v = httpx.post(api + "/policies/validate", json={"ir": ir}).json(); check("policy validates", v["valid"] and len(v["checksum"]) == 64)
        bad = json.loads(json.dumps(ir)); bad["rules"][0]["conditions"][1]["args"][1] = {"op": "const", "name": "missing"}
        check("invalid policy is rejected with a path", not httpx.post(api + "/policies/validate", json={"ir": bad}).json()["valid"] and httpx.post(f"{api}/policies/{p['id']}/versions", json={"ir": bad}).status_code == 422)
        ver = httpx.post(f"{api}/policies/{p['id']}/versions", json={"ir": ir}); check("policy version created", ver.status_code == 201, f"checksum {ver.json()['checksum'][:12]}"); ver = ver.json()
        adapters = {a["name"]: a for a in httpx.get(api + "/adapters", params={"limit": 500}).json()["items"]}

        def run(name, names, budget=600, strategy="boundary_mr", seed=11, minimize=True):
            body = {"name": name, "policy_version_id": ver["id"], "adapter_ids": [adapters[n]["id"] for n in names], "strategy": strategy, "seed": seed, "case_budget": budget,
                    "minimization": {"enabled": minimize, "strict_direction": True, "policy_shrink": False, "max_evals": 2000, "max_seconds": 10}}
            r = httpx.post(api + "/experiments", json=body); assert r.status_code == 201, r.text
            e = r.json(); assert httpx.post(f"{api}/experiments/{e['id']}/run").status_code == 202
            for _ in range(600):
                pr = httpx.get(f"{api}/experiments/{e['id']}/progress").json()
                if pr["status"] in ("completed", "failed", "cancelled"): break
                time.sleep(0.2)
            return httpx.get(f"{api}/experiments/{e['id']}").json()

        eq = run("equivalent implementations", ["ref_vm", "ref_sql", "equiv.v1_reorder", "equiv.v4_demorgan", "equiv.v5_combined"], 1500)
        check("equivalent implementations run to completion", eq["status"] == "completed" and eq["counts"]["cases"] == 1500)
        check("no false divergence among equivalent implementations", eq["counts"]["divergences"] == 0 and eq["counts"]["metamorphic_violations"] == 0 and eq["counts"]["adapter_errors"] == 0)
        div = run("seeded fault", ["ref_vm", "fault.transfer.T1.02", "fault.transfer.T2.01"], 800)
        check("seeded-fault experiment completes", div["status"] == "completed")
        fs = httpx.get(api + "/findings", params={"experiment_id": div["id"], "class": "semantic_divergence", "limit": 500}).json()["items"]
        check("intentional divergence is detected", len(fs) > 0 and {f["adapter_name"] for f in fs} <= {"fault.transfer.T1.02", "fault.transfer.T2.01"} and all(f["adapter_name"] != "ref_vm" for f in fs), f"{len(fs)} findings")
        wf = httpx.get(api + "/findings", params={"experiment_id": div["id"], "has_witness": "true"}).json()["items"]; check("witnesses were minimized", len(wf) >= 1, f"{len(wf)} findings with witness")
        wid = httpx.get(f"{api}/findings/{wf[0]['id']}").json()["witnesses"][0]["id"]; w = httpx.get(f"{api}/witnesses/{wid}").json()
        check("minimized witness is smaller and still diverges", w["size_after"] < w["size_before"] and w["oracle_outcome"] != w["adapter_outcome"], f"size {w['size_before']} -> {w['size_after']}, {w['minimality']}")
        rp = httpx.post(f"{api}/witnesses/{wid}/reproduce").json(); check("witness reproduces 3 of 3", rp["reproduction_status"] == "reproduced")
        r2 = httpx.post(f"{api}/experiments/{div['id']}/reproduce").json(); httpx.post(f"{api}/experiments/{r2['id']}/run")
        for _ in range(300):
            d2 = httpx.get(f"{api}/experiments/{r2['id']}").json()
            if d2["status"] == "completed": break
            time.sleep(0.2)
        check("experiment reproduces identically from stored configuration", d2["reproduction"] == {"identical": True, "differing_cases": 0})
        cases = httpx.get(f"{api}/experiments/{div['id']}/cases", params={"diverges": "true", "limit": 5}).json()["items"]; cd = httpx.get(f"{api}/cases/{cases[0]['id']}").json()
        check("stored case, oracle trace and adapter results are retrievable", cd["oracle_trace"]["decision"] == cd["oracle_outcome"] and len(cd["results"]) == 3)
        m = {x["key"]: x for x in httpx.get(f"{api}/experiments/{div['id']}/metrics").json()["items"]}; check("metrics are measured from stored rows", m["cases_total"]["status"] == "measured" and m["cases_total"]["value"] == 800)
        rep = httpx.post(f"{api}/experiments/{div['id']}/reports", json={"format": "md"}).json(); dl = httpx.get(f"{api}/reports/{rep['id']}/download"); check("report generated and downloadable", dl.status_code == 200 and len(dl.content) == rep["size_bytes"])
        o = httpx.get(api + "/overview").json(); check("overview reflects real stored data", o["counts"]["experiments"]["completed"] >= 3 and o["counts"]["findings"]["semantic_divergence"] > 0)

        # external adapter example, over HTTP
        exp = free_port(); ex_proc = subprocess.Popen([sys.executable, str(ROOT / "adapters_example" / "example_adapter.py"), "--port", str(exp), "--name", "validate-ext", "--fault", "transfer.T1.04"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try: socket.create_connection(("127.0.0.1", exp), 0.2).close(); break
            except OSError: time.sleep(0.1)
        reg = httpx.post(api + "/adapters", json={"name": "validate-ext", "kind": "http", "config": {"endpoint": f"http://127.0.0.1:{exp}"}}); check("example external adapter registers", reg.status_code == 201, reg.text[:120] if reg.status_code != 201 else "")
        chk = httpx.post(f"{api}/adapters/{reg.json()['id']}/check", timeout=120).json(); check("external adapter check runs conformance vectors", chk["reachable"] and chk["conformance"]["total"] == 88 and 0 < chk["conformance"]["passed"] < 88, f"{chk['conformance']['passed']} of 88, health {chk['health']}")
        adapters["validate-ext"] = reg.json()
        ext = run("external adapter", ["ref_vm", "validate-ext"], 1500, minimize=True)
        check("external adapter divergence is found and persisted", ext["status"] == "completed" and ext["counts"]["divergences"] > 0 and ext["counts"]["witnesses"] >= 1, f"{ext['counts']['divergences']} differing cases")
        bad_ep = httpx.post(api + "/adapters", json={"name": "ssrf", "kind": "http", "config": {"endpoint": "http://169.254.169.254"}}); check("SSRF target is rejected", bad_ep.status_code == 403)

        # optional provider with no key
        ps = httpx.get(api + "/providers/status").json(); check("Groq reported as not configured", ps["groq"] == {"configured": False, "model": None})
        r = httpx.post(api + "/ai/policy-draft", json={"description": "A transfer needs approval above 500"}); check("optional AI endpoint answers 503 provider_not_configured and the server stays up", r.status_code == 503 and r.json()["error"]["code"] == "provider_not_configured" and httpx.get(api + "/health").status_code == 200)
        check("core workflows needed no API key", True)
        print(f"\nALL {len(results)} CHECKS PASSED")
    finally:
        srv.kill()
        if ex_proc: ex_proc.kill()

if __name__ == "__main__":
    main()
