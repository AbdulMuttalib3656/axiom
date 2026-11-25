import json, os, sys, tempfile, threading, time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("AXIOM_REPORTS_DIR", tempfile.mkdtemp(prefix="axiom-reports-"))
os.environ.pop("GROQ_API_KEY", None)
from axiom.api.app import create_app      # noqa: E402
from axiom.ir.validate import validate_policy   # noqa: E402

def load_policy(pid: str) -> dict:
    return json.loads((ROOT / "examples" / "policies" / f"{pid}.json").read_text(encoding="utf-8"))

def all_vectors():
    out = []
    for f in sorted((ROOT / "conformance").glob("*.vectors.json")):
        d = json.loads(f.read_text(encoding="utf-8")); pol = load_policy(d["policy_file"].split("/")[-1][:-5])
        out += [(d["vector_set"], pol, v) for v in d["vectors"]]
    return out

@pytest.fixture(scope="session")
def vectors(): return all_vectors()

@pytest.fixture()
def client(tmp_path):
    app = create_app(tmp_path / "t.db", testing=True)
    with TestClient(app, base_url="http://testserver") as c:
        c.app_state = app.state.axiom
        yield c

class Api:
    """Small helper around the TestClient for readable tests."""
    def __init__(self, c): self.c = c
    def ok(self, method, path, expect=(200, 201, 202, 204), **kw):
        r = self.c.request(method, "/api/v1" + path, **kw)
        assert r.status_code in expect, (method, path, r.status_code, r.text[:500])
        return r.json() if r.content else None
    def policy_version(self, pid="transfer-v1"):
        found = [x for x in self.ok("GET", "/policies?limit=500")["items"] if x["name"] == pid]
        p = found[0] if found else self.ok("POST", "/policies", json={"name": pid, "description": "t"})
        v = self.c.post(f"/api/v1/policies/{p['id']}/versions", json={"ir": load_policy(pid)}).json()
        return p, v
    def adapter(self, name):
        items = self.ok("GET", f"/adapters?limit=500")["items"]
        return next(a for a in items if a["name"] == name)
    def wait(self, eid, timeout=60):
        t = time.time()
        while time.time() - t < timeout:
            p = self.ok("GET", f"/experiments/{eid}/progress")
            if p["status"] in ("completed", "failed", "cancelled"): return p
            time.sleep(0.1)
        raise AssertionError("experiment did not finish")

@pytest.fixture()
def api(client): return Api(client)
