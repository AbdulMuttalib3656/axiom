"""Frontend/backend alignment evidence (docs/FRONTEND_BACKEND_ALIGNMENT.md)."""
import re
import yaml
from axiom.api.handlers import HANDLERS
from conftest import ROOT

def spec():
    return yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))

def ops(s):
    return {op["operationId"]: (m.upper(), p) for p, item in s["paths"].items() for m, op in item.items()}

def test_alignment_doc_lists_exactly_the_contract_operations():
    s = spec(); contract = ops(s)
    doc = (ROOT / "docs" / "FRONTEND_BACKEND_ALIGNMENT.md").read_text(encoding="utf-8")
    rows = set(re.findall(r"`(\w+)` — (GET|POST|PATCH|DELETE) `/api/v1(/[^`]*)`", doc))
    assert rows, "no rows parsed"
    for oid, method, path in rows:
        assert contract.get(oid) == (method, path), f"alignment row {oid} {method} {path} is not in the contract"
    assert {r[0] for r in rows} == set(contract), set(contract) ^ {r[0] for r in rows}

def test_every_operation_has_handler_route_and_api_doc(client):
    s = spec(); contract = ops(s)
    assert set(HANDLERS) == set(contract)
    routes = {(m, r.path) for r in client.app.routes if hasattr(r, "methods") for m in r.methods}
    api = (ROOT / "docs" / "09_API_CONTRACT.md").read_text(encoding="utf-8")
    for oid, (m, p) in contract.items():
        assert (m, "/api/v1" + p) in routes and f"`{oid}`" in api, oid

def test_database_sources_named_in_alignment_exist():
    doc = (ROOT / "docs" / "FRONTEND_BACKEND_ALIGNMENT.md").read_text(encoding="utf-8")
    schema = (ROOT / "docs" / "05_BACKEND_SCHEMA.md").read_text(encoding="utf-8")
    tables = set(re.findall(r"^## (\w+)$", schema, re.M))
    for line in doc.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 7 and cells[6] == "Implemented":
            for t in re.findall(r"[a-z_]+", cells[5].split("(")[0]):
                if len(t) < 5 or t in {"schema_migrations", "process", "config", "environment", "client", "side"}: continue
                assert t in tables, (t, cells[5])

def test_enums_in_contract_match_database_checks(client):
    s = spec()["components"]["schemas"]; db = client.app_state.db
    sql = " ".join(r[0] for r in db.q("SELECT sql FROM sqlite_master WHERE type='table'") if r[0])
    for name in ("ExperimentStatus", "FindingClass", "Direction", "Minimality", "AdapterKind", "AdapterCategory", "CaseOrigin", "Strategy", "ReportFormat", "SuiteStatus"):
        for v in s[name]["enum"]:
            assert f"'{v}'" in sql, (name, v)
