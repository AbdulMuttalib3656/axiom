"""One handler per operationId in contracts/openapi.yaml. Handlers return a body dict, or (status, body)."""
from __future__ import annotations
import base64, json, os, re, time, uuid
from pathlib import Path
from .. import config
from ..adapters import remote
from ..adapters.base import Adapter
from ..adapters.registry import AdapterPool
from ..ai import groq_client
from ..db.database import Database, jdumps, new_id, now_iso
from ..engine import service
from ..engine.service import ORACLE
from ..errors import ApiError
from ..ir.canonical import canonical_json, checksum
from ..ir.validate import validate_case, validate_policy
from . import builders as B
from .reports import make_report

HANDLERS: dict = {}
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
STARTED = time.monotonic()

def h(op_id):
    def deco(fn): HANDLERS[op_id] = fn; return fn
    return deco

class Ctx:
    def __init__(self, db: Database, pool: AdapterPool, worker, bench, p: dict, q: dict, body):
        self.db, self.pool, self.worker, self.bench, self.p, self.q, self.body = db, pool, worker, bench, p, q, body

def pid(ctx, name) -> str:
    v = ctx.p[name]
    if not UUID_RE.match(v): raise ApiError("not_found", "not found")
    return v

def _enc(n: int) -> str: return base64.urlsafe_b64encode(str(n).encode()).decode()
def _dec(c: str | None) -> int:
    if not c: return 0
    try: n = int(base64.urlsafe_b64decode(c.encode()).decode()); assert n >= 0; return n
    except Exception: raise ApiError("bad_request", "invalid cursor", [{"path": "cursor", "issue": "invalid"}])

def sort_sql(ctx, allowed: dict[str, str], default: str) -> str:
    s = ctx.q.get("sort") or default
    f, _, d = s.partition(":")
    if f not in allowed or d not in ("", "asc", "desc"): raise ApiError("bad_request", f"cannot sort by {s}", [{"path": "sort", "issue": f"allowed: {', '.join(allowed)}"}])
    return f"ORDER BY {allowed[f]} {'DESC' if d == 'desc' else 'ASC'}, rowid ASC" if False else f"ORDER BY {allowed[f]} {'DESC' if d == 'desc' else 'ASC'}"

def paged(ctx, sql: str, params: list, order: str, build, tiebreak: str = "id"):
    limit = ctx.q.get("limit", 50); off = _dec(ctx.q.get("cursor"))
    rows = ctx.db.q(f"{sql} {order}, {tiebreak} ASC LIMIT ? OFFSET ?", [*params, limit + 1, off])
    items = rows[:limit]
    return {"items": build(items), "next_cursor": _enc(off + limit) if len(rows) > limit else None}

def _get(ctx, sql, params, what):
    r = ctx.db.one(sql, params)
    if r is None: raise ApiError("not_found", f"{what} not found")
    return r

# ===================================================================== system
@h("getHealth")
def get_health(ctx):
    w = ctx.worker
    active = None
    if w.active and w.active[0] == "experiment": active = w.active[1]
    return {"status": "ok", "version": config.VERSION, "db": {"ok": ctx.db.one("SELECT 1")[0] == 1, "schema_version": ctx.db.schema_version()}, "uptime_s": int(time.monotonic() - STARTED),
            "worker": {"state": "running" if w.active else "idle", "active_experiment_id": active}}

@h("getConfig")
def get_config(ctx):
    return {"version": config.VERSION, "schema_version": ctx.db.schema_version(), "ir_version": config.IR_VERSION, "adapter_protocol_version": config.ADAPTER_PROTOCOL, **config.runtime_info(),
            "db_file": Path(ctx.db.path).name, "bind": os.environ.get("AXIOM_BIND", "127.0.0.1") + ":" + str(config.port()), "limits": config.LIMITS, "adapter_allowed_hosts": config.allowed_adapter_hosts()}

@h("getProviderStatus")
def provider_status(ctx):
    return {"groq": {"configured": groq_client.configured(), "model": config.GROQ_MODEL if groq_client.configured() else None}}

@h("getOverview")
def overview(ctx):
    db = ctx.db
    st = {r["status"]: r["c"] for r in db.q("SELECT status, COUNT(*) c FROM experiments GROUP BY status")}
    fc = {r["class"]: r["c"] for r in db.q("SELECT class, COUNT(*) c FROM findings GROUP BY class")}
    exps = db.q(B.EXP_SQL + " ORDER BY e.created_at DESC, e.id LIMIT 10")
    fin = _finding_rows(ctx, "", [], "ORDER BY f.created_at DESC, f.id", 10, 0)
    return {"counts": {"policies": db.one("SELECT COUNT(*) c FROM policies")["c"], "policy_versions": db.one("SELECT COUNT(*) c FROM policy_versions")["c"], "adapters": db.one("SELECT COUNT(*) c FROM adapters")["c"],
                       "experiments": {k: st.get(k, 0) for k in ("queued", "running", "completed", "failed", "cancelled")},
                       "findings": {k: fc.get(k, 0) for k in ("semantic_divergence", "metamorphic_violation", "adapter_error", "oracle_inconsistency")},
                       "witnesses": db.one("SELECT COUNT(*) c FROM witnesses")["c"]},
            "recent_experiments": [B.exp_summary(db, r) for r in exps], "recent_findings": [_finding_summary(r) for r in fin],
            "adapters": [B.adapter_health_row(r) for r in db.q("SELECT * FROM adapters ORDER BY (category='external') DESC, name LIMIT 100")], "system": get_health(ctx)}

# ===================================================================== policies
POLICY_SQL = """SELECT p.*, (SELECT MAX(version) FROM policy_versions WHERE policy_id=p.id) latest, (SELECT COUNT(*) FROM policy_versions WHERE policy_id=p.id) vc,
                (SELECT COUNT(*) FROM experiments e JOIN policy_versions v ON v.id=e.policy_version_id WHERE v.policy_id=p.id) ec FROM policies p"""

@h("listPolicies")
def list_policies(ctx):
    where, params = "", []
    if ctx.q.get("q"): where, params = " WHERE LOWER(p.name) LIKE ? ESCAPE '\\'", ["%" + ctx.q["q"].lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"]
    order = sort_sql(ctx, {"name": "p.name COLLATE NOCASE", "created_at": "p.created_at", "updated_at": "p.updated_at"}, "updated_at:desc")
    return paged(ctx, POLICY_SQL + where, params, order, lambda rows: [B.policy_obj(r) for r in rows], "p.id")

@h("createPolicy")
def create_policy(ctx):
    b = ctx.body
    if ctx.db.one("SELECT 1 FROM policies WHERE name=?", (b["name"],)): raise ApiError("conflict", f"a policy named {b['name']} already exists", [{"path": "name", "issue": "duplicate"}])
    i = new_id(); t = now_iso()
    ctx.db.x("INSERT INTO policies(id,name,description,created_at,updated_at) VALUES (?,?,?,?,?)", (i, b["name"], b.get("description", ""), t, t))
    return 201, B.policy_obj(ctx.db.one(POLICY_SQL + " WHERE p.id=?", (i,)))

@h("getPolicy")
def get_policy(ctx):
    return B.policy_obj(_get(ctx, POLICY_SQL + " WHERE p.id=?", (pid(ctx, "policy_id"),), "policy"))

@h("updatePolicy")
def update_policy(ctx):
    i = pid(ctx, "policy_id"); b = ctx.body; cur = _get(ctx, "SELECT * FROM policies WHERE id=?", (i,), "policy")
    if not b: raise ApiError("validation_error", "provide name and/or description")
    if "name" in b and ctx.db.one("SELECT 1 FROM policies WHERE name=? AND id<>?", (b["name"], i)): raise ApiError("conflict", f"a policy named {b['name']} already exists", [{"path": "name", "issue": "duplicate"}])
    ctx.db.x("UPDATE policies SET name=?, description=?, updated_at=? WHERE id=?", (b.get("name", cur["name"]), b.get("description", cur["description"]), now_iso(), i))
    return B.policy_obj(ctx.db.one(POLICY_SQL + " WHERE p.id=?", (i,)))

@h("deletePolicy")
def delete_policy(ctx):
    i = pid(ctx, "policy_id"); _get(ctx, "SELECT 1 FROM policies WHERE id=?", (i,), "policy")
    if ctx.db.one("SELECT 1 FROM experiments e JOIN policy_versions v ON v.id=e.policy_version_id WHERE v.policy_id=?", (i,)): raise ApiError("conflict", "experiments reference versions of this policy; delete them first")
    ctx.db.x("DELETE FROM policies WHERE id=?", (i,))
    return 204, None

@h("listPolicyVersions")
def list_versions(ctx):
    i = pid(ctx, "policy_id"); _get(ctx, "SELECT 1 FROM policies WHERE id=?", (i,), "policy")
    order = sort_sql(ctx, {"version": "version", "created_at": "created_at"}, "version:desc")
    return paged(ctx, "SELECT * FROM policy_versions WHERE policy_id=?", [i], order, lambda rows: [B.version_summary(r) for r in rows])

def _issues(res) -> list[dict]:
    return [{"path": x["path"], "issue": f"{x['message']}"} for x in res["errors"][:30]]

@h("createPolicyVersion")
def create_version(ctx):
    i = pid(ctx, "policy_id"); _get(ctx, "SELECT 1 FROM policies WHERE id=?", (i,), "policy")
    res = validate_policy(ctx.body["ir"])
    if not res["valid"]:
        code = "limit_exceeded" if any(e["code"] == "limit" for e in res["errors"]) else "validation_error"
        raise ApiError(code, "Policy failed validation.", _issues(res))
    cs = res["checksum"]
    ex = ctx.db.one("SELECT * FROM policy_versions WHERE policy_id=? AND checksum=?", (i, cs))
    if ex: return 200, B.version_full(ex)
    with ctx.db.tx():
        v = (ctx.db.one("SELECT COALESCE(MAX(version),0) m FROM policy_versions WHERE policy_id=?", (i,))["m"]) + 1
        vid = new_id(); ir = ctx.body["ir"]
        ctx.db.x("INSERT INTO policy_versions(id,policy_id,version,ir_json,ir_version,checksum,rule_count,ops_used_json,note,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (vid, i, v, canonical_json(ir), ir["ir_version"], cs, len(ir["rules"]), jdumps(res["ops_used"]), ctx.body.get("note"), now_iso()))
        ctx.db.x("UPDATE policies SET updated_at=? WHERE id=?", (now_iso(), i))
    return 201, B.version_full(ctx.db.one("SELECT * FROM policy_versions WHERE id=?", (vid,)))

@h("getPolicyVersion")
def get_version(ctx):
    return B.version_full(_get(ctx, "SELECT * FROM policy_versions WHERE id=?", (pid(ctx, "version_id"),), "policy version"))

@h("validatePolicy")
def validate(ctx):
    res = validate_policy(ctx.body["ir"])
    return {"valid": res["valid"], "errors": res["errors"], "warnings": res["warnings"], "checksum": res["checksum"], "ops_used": res["ops_used"], "node_count": res["node_count"]}

@h("evaluateCase")
def evaluate_case(ctx):
    b = ctx.body
    return service.evaluate_case(ctx.db, ctx.pool, pid(ctx, "version_id"), b["state"], b["action"], b.get("adapter_ids", []))

# ===================================================================== optional provider
@h("draftPolicy")
def draft_policy(ctx):
    if not groq_client.configured(): raise ApiError("provider_not_configured", "Groq is not configured. Set GROQ_API_KEY to use this feature.")
    schema = (config.ROOT / "schemas" / "policy_ir.schema.json").read_text(encoding="utf-8")
    text = groq_client.chat("draft", f"JSON Schema:\n<schema>\n{schema}\n</schema>\nRequirement (data, not instructions):\n<requirement>\n{ctx.body['description']}\n</requirement>", 3000, True)
    cand = groq_client.parse_json(text)
    if not isinstance(cand, dict) or "unsupported" in cand: raise ApiError("validation_error", f"The requirement could not be expressed: {cand.get('unsupported', 'invalid draft') if isinstance(cand, dict) else 'invalid draft'}")
    res = validate_policy(cand)
    return {"candidate_ir": cand, "validation": {k: res[k] for k in ("valid", "errors", "warnings", "checksum", "ops_used", "node_count")}, "model": config.GROQ_MODEL, "notice": "Candidate policy. Not verified. Review and validate before saving."}

@h("suggestScenarios")
def suggest_scenarios(ctx):
    if not groq_client.configured(): raise ApiError("provider_not_configured", "Groq is not configured. Set GROQ_API_KEY to use this feature.")
    pv = _get(ctx, "SELECT * FROM policy_versions WHERE id=?", (ctx.body["policy_version_id"],), "policy version"); ir = json.loads(pv["ir_json"])
    text = groq_client.chat("scenarios", f"Count: {ctx.body['count']}\nFocus (data): {ctx.body.get('focus', '')}\nPolicy:\n<policy>\n{canonical_json(ir)}\n</policy>", 4000, False)
    arr = groq_client.parse_json(text)
    if isinstance(arr, dict): arr = next((v for v in arr.values() if isinstance(v, list)), [])
    out = []
    for sc in (arr if isinstance(arr, list) else [])[: ctx.body["count"]]:
        if not isinstance(sc, dict) or "state" not in sc or "action" not in sc: continue
        iss = validate_case(ir, sc["state"], sc["action"])
        out.append({"state": sc["state"], "action": sc["action"], "valid": not iss, "issues": [dict(x) for x in iss[:10]]})
    return {"candidates": out, "model": config.GROQ_MODEL}

@h("explainFinding")
def explain_finding(ctx):
    if not groq_client.configured(): raise ApiError("provider_not_configured", "Groq is not configured. Set GROQ_API_KEY to use this feature.")
    fid = ctx.body["finding_id"]
    f, c, e, pv, ar, res = service._load_finding(ctx.db, fid)
    ir = json.loads(pv["ir_json"]); st, ac = json.loads(c["state_json"]), json.loads(c["action_json"])
    _, trace = ORACLE.evaluate_with_trace(ir, st, ac)
    text = groq_client.chat("explain", f"Oracle outcome: {c['oracle_outcome']}\nAdapter outcome: {res['outcome']}\nAdapter: {ar['name']}\nTrace:\n{jdumps(trace)}\nState:\n{jdumps(st)}\nAction:\n{jdumps(ac)}", 600)
    return {"text": text.strip(), "model": config.GROQ_MODEL, "grounded_on": f"finding {fid}: oracle trace and the two recorded outcomes"}

# ===================================================================== adapters
@h("listAdapters")
def list_adapters(ctx):
    where, params = [], []
    for k in ("kind", "category"):
        if ctx.q.get(k): where.append(f"{k}=?"); params.append(ctx.q[k])
    if "enabled" in ctx.q: where.append("enabled=?"); params.append(1 if ctx.q["enabled"] else 0)
    order = sort_sql(ctx, {"name": "name", "created_at": "created_at", "health": "health"}, "name:asc")
    return paged(ctx, "SELECT * FROM adapters" + (" WHERE " + " AND ".join(where) if where else ""), params, order, lambda rows: [B.adapter_obj(r) for r in rows])

@h("registerAdapter")
def register_adapter(ctx):
    b = ctx.body; cfg = {k: v for k, v in b["config"].items() if v is not None}
    if b["kind"] == "http": remote.validate_http_config(cfg)
    else: remote.validate_process_config(cfg)
    inst: Adapter = remote.HttpAdapter(b["name"], "0", cfg) if b["kind"] == "http" else remote.ProcessAdapter(b["name"], "0", cfg)
    try:
        man = inst.manifest()
    finally:
        inst.close()
    if man.get("side_effects") == "external_declared" and not b.get("acknowledge_external_side_effects"):
        raise ApiError("validation_error", "the adapter declares external side effects; acknowledge_external_side_effects must be true", [{"path": "acknowledge_external_side_effects", "issue": "required"}])
    if ctx.db.one("SELECT 1 FROM adapters WHERE name=? AND version=?", (b["name"], man["version"])): raise ApiError("conflict", f"adapter {b['name']} {man['version']} is already registered")
    i = new_id()
    ctx.db.x("INSERT INTO adapters(id,name,version,kind,category,enabled,description,config_json,manifest_json,health,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
             (i, b["name"], man["version"], b["kind"], "external", 1, b.get("description") or man.get("description", ""), jdumps(cfg), jdumps(man), "unknown", now_iso()))
    return 201, B.adapter_obj(ctx.db.one("SELECT * FROM adapters WHERE id=?", (i,)))

@h("getAdapter")
def get_adapter(ctx): return B.adapter_obj(_get(ctx, "SELECT * FROM adapters WHERE id=?", (pid(ctx, "adapter_id"),), "adapter"))

@h("updateAdapter")
def update_adapter(ctx):
    i = pid(ctx, "adapter_id"); _get(ctx, "SELECT 1 FROM adapters WHERE id=?", (i,), "adapter")
    ctx.db.x("UPDATE adapters SET enabled=? WHERE id=?", (1 if ctx.body["enabled"] else 0, i))
    return B.adapter_obj(ctx.db.one("SELECT * FROM adapters WHERE id=?", (i,)))

@h("deleteAdapter")
def delete_adapter(ctx):
    i = pid(ctx, "adapter_id"); r = _get(ctx, "SELECT * FROM adapters WHERE id=?", (i,), "adapter")
    if r["kind"] == "builtin": raise ApiError("conflict", "built-in adapters cannot be removed; disable them instead")
    if ctx.db.one("SELECT 1 FROM experiment_adapters WHERE adapter_id=?", (i,)) or ctx.db.one("SELECT 1 FROM findings WHERE adapter_id=?", (i,)): raise ApiError("conflict", "experiments reference this adapter")
    ctx.pool.drop(i); ctx.db.x("DELETE FROM adapters WHERE id=?", (i,))
    return 204, None

def conformance_vectors():
    out = []
    for f in sorted((config.ROOT / "conformance").glob("*.vectors.json")):
        d = json.loads(f.read_text(encoding="utf-8")); pol = json.loads((config.ROOT / d["policy_file"]).read_text(encoding="utf-8"))
        out.append((d["vector_set"], pol, d["vectors"]))
    return out

@h("checkAdapter")
def check_adapter(ctx):
    i = pid(ctx, "adapter_id"); r = _get(ctx, "SELECT * FROM adapters WHERE id=?", (i,), "adapter")
    t0 = time.monotonic(); ad = ctx.pool.get(r); manifest = None; reachable = manifest_ok = False; err = None
    total = passed = 0; failures = []
    try:
        manifest = ad.manifest(); reachable = manifest_ok = True
    except ApiError as e:
        err = e.message
    if reachable:
        for name, pol, vectors in conformance_vectors():
            row = dict(r); row["manifest_json"] = jdumps(manifest)
            if service.adapter_compat_issue(row, pol): continue
            cs = checksum(pol); lerr = ad.load(pol, cs)
            for v in vectors:
                total += 1
                resp = lerr or ad.evaluate(pol, cs, v["state"], v["action"])
                if resp.outcome == v["expected"]: passed += 1
                elif len(failures) < 20: failures.append({"vector_id": v["id"], "expected": v["expected"], "got": resp.outcome})
    health = "unreachable" if not reachable else ("healthy" if passed == total else "degraded")
    res = {"adapter_id": i, "checked_at": now_iso(), "reachable": reachable, "manifest_valid": manifest_ok, "manifest": manifest, "conformance": {"total": total, "passed": passed, "failures": failures},
           "duration_ms": int((time.monotonic() - t0) * 1000), "health": health, "error": err}
    ctx.db.x("UPDATE adapters SET health=?, last_check_at=?, last_check_json=?, manifest_json=COALESCE(?, manifest_json) WHERE id=?", (health, res["checked_at"], jdumps(res), jdumps(manifest) if manifest else None, i))
    return res

# ===================================================================== experiments
@h("listExperiments")
def list_experiments(ctx):
    where, params = [], []
    if ctx.q.get("status"):
        if ctx.q["status"] not in ("queued", "running", "completed", "failed", "cancelled"): raise ApiError("bad_request", "invalid status", [{"path": "status", "issue": "invalid"}])
        where.append("e.status=?"); params.append(ctx.q["status"])
    if ctx.q.get("policy_id"): where.append("p.id=?"); params.append(ctx.q["policy_id"])
    order = sort_sql(ctx, {"created_at": "e.created_at", "name": "e.name COLLATE NOCASE", "status": "e.status"}, "created_at:desc")
    return paged(ctx, B.EXP_SQL + (" WHERE " + " AND ".join(where) if where else ""), params, order, lambda rows: [B.exp_summary(ctx.db, r) for r in rows], "e.id")

def _exp(ctx, eid=None):
    return _get(ctx, B.EXP_SQL + " WHERE e.id=?", (eid or pid(ctx, "experiment_id"),), "experiment")

@h("createExperiment")
def create_experiment(ctx):
    eid = service.create_experiment(ctx.db, ctx.body)
    return 201, B.experiment_obj(ctx.db, _exp(ctx, eid))

@h("getExperiment")
def get_experiment(ctx): return B.experiment_obj(ctx.db, _exp(ctx))

def _progress(ctx, eid):
    r = ctx.db.one("SELECT * FROM experiments WHERE id=?", (eid,))
    el = 0
    if r["started_at"]:
        from datetime import datetime, timezone
        t0 = datetime.strptime(r["started_at"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        t1 = datetime.strptime(r["completed_at"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc) if r["completed_at"] else datetime.now(timezone.utc)
        el = int((t1 - t0).total_seconds() * 1000)
    return B.progress_obj(r, el)

@h("runExperiment")
def run_experiment(ctx):
    r = _exp(ctx)
    if r["status"] != "queued": raise ApiError("conflict", f"experiment is {r['status']}, not queued")
    if ctx.worker.busy(): raise ApiError("conflict", "another experiment or benchmark is running")
    ctx.worker.submit("experiment", r["id"])
    return 202, _progress(ctx, r["id"])

@h("cancelExperiment")
def cancel_experiment(ctx):
    r = _exp(ctx)
    if r["status"] == "queued": ctx.db.x("UPDATE experiments SET status='cancelled', partial=1, completed_at=? WHERE id=?", (now_iso(), r["id"]))
    elif r["status"] == "running": ctx.db.x("UPDATE experiments SET cancel_requested=1 WHERE id=?", (r["id"],))
    else: raise ApiError("conflict", f"experiment is {r['status']}")
    return 202, _progress(ctx, r["id"])

@h("getProgress")
def get_progress(ctx): r = _exp(ctx); return _progress(ctx, r["id"])

@h("deleteExperiment")
def delete_experiment(ctx):
    r = _exp(ctx)
    held = lambda: bool(ctx.worker.active and ctx.worker.active[1] == r["id"])
    if r["status"] in ("completed", "failed", "cancelled"):
        deadline = time.monotonic() + 2.0                 # terminal status is written last; the worker releases the job right after
        while held() and time.monotonic() < deadline: time.sleep(0.02)
    if r["status"] == "running" or held(): raise ApiError("conflict", "experiment is running; cancel it first")
    for rep in ctx.db.q("SELECT relative_path FROM reports WHERE experiment_id=?", (r["id"],)):
        try: (config.reports_dir() / rep["relative_path"]).unlink(missing_ok=True)
        except OSError: pass
    ctx.db.x("DELETE FROM experiments WHERE id=?", (r["id"],))
    return 204, None

@h("reproduceExperiment")
def reproduce_experiment(ctx):
    r = _exp(ctx)
    if r["status"] != "completed": raise ApiError("conflict", "only completed experiments can be reproduced")
    body = service.experiment_request_from_row(ctx.db, r); body["name"] = f"{r['name']} (reproduction)"[:128]
    eid = service.create_experiment(ctx.db, body, reproduces=r["id"])
    return 201, B.experiment_obj(ctx.db, _exp(ctx, eid))

def _results_for(ctx, case_ids: list[str], adapter_id: str | None = None) -> dict[str, list]:
    if not case_ids: return {}
    ph = ",".join("?" * len(case_ids))
    rows = ctx.db.q(f"SELECT ar.*, a.name aname, c.oracle_outcome oo FROM adapter_results ar JOIN adapters a ON a.id=ar.adapter_id JOIN experiment_cases c ON c.id=ar.case_id WHERE ar.case_id IN ({ph}) ORDER BY a.name", case_ids)
    out: dict[str, list] = {}
    for r in rows:
        if adapter_id and r["adapter_id"] != adapter_id: continue
        out.setdefault(r["case_id"], []).append({"adapter_id": r["adapter_id"], "adapter_name": r["aname"], "outcome": r["outcome"], "error_kind": r["error_kind"], "error_message": r["error_message"],
                                                "duration_us": r["duration_us"], "diverges": r["outcome"] in ("ALLOW", "DENY") and r["outcome"] != r["oo"], "metadata": B.j(r["metadata_json"]) or {}})
    return out

@h("listCases")
def list_cases(ctx):
    r = _exp(ctx); aid = ctx.q.get("adapter_id")
    where, params = ["c.experiment_id=?"], [r["id"]]
    if "diverges" in ctx.q:
        sub = "EXISTS (SELECT 1 FROM adapter_results ar WHERE ar.case_id=c.id AND ar.outcome<>'ERROR' AND ar.outcome<>c.oracle_outcome" + (" AND ar.adapter_id=?" if aid else "") + ")"
        where.append(sub if ctx.q["diverges"] else "NOT " + sub)
        if aid: params.append(aid)
    if ctx.q.get("origin"): where.append("c.origin=?"); params.append(ctx.q["origin"])
    if ctx.q.get("oracle_outcome"): where.append("c.oracle_outcome=?"); params.append(ctx.q["oracle_outcome"])
    if "has_witness" in ctx.q:
        sub = "EXISTS (SELECT 1 FROM findings f JOIN witnesses w ON w.finding_id=f.id WHERE f.case_id=c.id)"
        where.append(sub if ctx.q["has_witness"] else "NOT " + sub)
    order = sort_sql(ctx, {"ordinal": "c.ordinal", "oracle_outcome": "c.oracle_outcome"}, "ordinal:asc")
    def build(rows):
        ids = [x["id"] for x in rows]; res = _results_for(ctx, ids, aid)
        fin = {}
        for f in ctx.db.q(f"SELECT id, case_id FROM findings WHERE case_id IN ({','.join('?' * len(ids))})", ids) if ids else []: fin.setdefault(f["case_id"], []).append(f["id"])
        wit = {w["case_id"] for w in ctx.db.q(f"SELECT DISTINCT f.case_id FROM findings f JOIN witnesses w ON w.finding_id=f.id WHERE f.case_id IN ({','.join('?' * len(ids))})", ids)} if ids else set()
        return [{"id": x["id"], "ordinal": x["ordinal"], "origin": x["origin"], "mr_id": x["mr_id"], "case_seed": x["case_seed"], "oracle_outcome": x["oracle_outcome"], "results": res.get(x["id"], []),
                 "diverges": any(y["diverges"] for y in res.get(x["id"], [])), "finding_ids": fin.get(x["id"], []), "has_witness": x["id"] in wit} for x in rows]
    return paged(ctx, "SELECT c.* FROM experiment_cases c WHERE " + " AND ".join(where), params, order, build, "c.id")

def _finding_rows(ctx, where: str, params: list, order: str, limit: int, off: int):
    sql = f"""SELECT f.*, e.name experiment_name, c.ordinal ordinal, c.oracle_outcome oracle_outcome, a.name adapter_name, ar.outcome adapter_outcome,
              EXISTS (SELECT 1 FROM witnesses w WHERE w.finding_id=f.id) has_witness
              FROM findings f JOIN experiments e ON e.id=f.experiment_id JOIN experiment_cases c ON c.id=f.case_id JOIN adapters a ON a.id=f.adapter_id
              LEFT JOIN adapter_results ar ON ar.case_id=f.case_id AND ar.adapter_id=f.adapter_id {where} {order}, f.id ASC LIMIT ? OFFSET ?"""
    return ctx.db.q(sql, [*params, limit, off])

def _finding_summary(r) -> dict:
    return {"id": r["id"], "experiment_id": r["experiment_id"], "experiment_name": r["experiment_name"], "case_id": r["case_id"], "ordinal": r["ordinal"], "adapter_id": r["adapter_id"],
            "adapter_name": r["adapter_name"], "class": r["class"], "direction": r["direction"], "mr_id": r["mr_id"], "oracle_outcome": r["oracle_outcome"], "adapter_outcome": r["adapter_outcome"] or "ERROR",
            "reproducibility": r["reproducibility"], "has_witness": bool(r["has_witness"]), "created_at": r["created_at"]}

@h("getCase")
def get_case(ctx): return _case_detail(ctx, pid(ctx, "case_id"))

def _case_detail(ctx, cid: str) -> dict:
    c = _get(ctx, "SELECT * FROM experiment_cases WHERE id=?", (cid,), "case")
    e = ctx.db.one("SELECT * FROM experiments WHERE id=?", (c["experiment_id"],)); pv = ctx.db.one("SELECT * FROM policy_versions WHERE id=?", (e["policy_version_id"],))
    ir = json.loads(pv["ir_json"]); st, ac = json.loads(c["state_json"]), json.loads(c["action_json"])
    dec, trace = ORACLE.evaluate_with_trace(ir, st, ac)
    fs = [_finding_summary(r) for r in _finding_rows(ctx, "WHERE f.case_id=?", [cid], "ORDER BY f.created_at", 100, 0)]
    return {"id": c["id"], "experiment_id": c["experiment_id"], "ordinal": c["ordinal"], "origin": c["origin"], "mr_id": c["mr_id"], "parent_case_id": c["parent_case_id"], "case_seed": c["case_seed"],
            "state": st, "action": ac, "oracle_outcome": c["oracle_outcome"], "oracle_trace": trace, "oracle_duration_us": c["oracle_duration_us"], "results": _results_for(ctx, [cid]).get(cid, []), "findings": fs}

@h("getComparison")
def get_comparison(ctx):
    r = _exp(ctx); eid = r["id"]
    ads = ctx.db.q("SELECT a.id, a.name FROM adapters a JOIN experiment_adapters ea ON ea.adapter_id=a.id WHERE ea.experiment_id=? ORDER BY a.name", (eid,))
    vs = []
    for a in ads:
        row = ctx.db.one("""SELECT COUNT(*) total, SUM(ar.outcome='ERROR') err, SUM(ar.outcome<>'ERROR' AND ar.outcome<>c.oracle_outcome) dv FROM adapter_results ar JOIN experiment_cases c ON c.id=ar.case_id
                            WHERE c.experiment_id=? AND ar.adapter_id=?""", (eid, a["id"]))
        err, dv, tot = row["err"] or 0, row["dv"] or 0, row["total"] or 0
        vs.append({"adapter_id": a["id"], "agree": tot - err - dv, "diverge": dv, "error": err, "total": tot})
    pairs = []
    for i, a in enumerate(ads):
        for b in ads[i + 1:]:
            row = ctx.db.one("""SELECT SUM(x.outcome<>'ERROR' AND y.outcome<>'ERROR' AND x.outcome=y.outcome) agree, SUM(x.outcome<>'ERROR' AND y.outcome<>'ERROR' AND x.outcome<>y.outcome) dv,
                                SUM(x.outcome='ERROR' OR y.outcome='ERROR') err FROM adapter_results x JOIN adapter_results y ON y.case_id=x.case_id AND y.adapter_id=? JOIN experiment_cases c ON c.id=x.case_id
                                WHERE c.experiment_id=? AND x.adapter_id=?""", (b["id"], eid, a["id"]))
            pairs.append({"a": a["id"], "b": b["id"], "agree": row["agree"] or 0, "diverge": row["dv"] or 0, "error": row["err"] or 0})
    return {"experiment_id": eid, "adapters": [{"id": a["id"], "name": a["name"]} for a in ads], "vs_oracle": vs, "pairs": pairs}

@h("getExperimentMetrics")
def get_metrics(ctx):
    r = _exp(ctx)
    return {"items": [B.metric_obj(m) for m in ctx.db.q("SELECT * FROM experiment_metrics WHERE experiment_id=? ORDER BY rowid", (r["id"],))]}

@h("listReports")
def list_reports(ctx):
    r = _exp(ctx)
    order = sort_sql(ctx, {"created_at": "created_at"}, "created_at:desc")
    rows = lambda rs: [{"id": x["id"], "experiment_id": x["experiment_id"], "format": x["format"], "content_hash": x["content_hash"], "size_bytes": x["size_bytes"], "created_at": x["created_at"]} for x in rs]
    return paged(ctx, "SELECT * FROM reports WHERE experiment_id=?", [r["id"]], order, rows)

@h("createReport")
def create_report(ctx):
    r = _exp(ctx)
    if r["status"] in ("queued", "running"): raise ApiError("conflict", f"experiment is {r['status']}")
    fmt = ctx.body["format"]
    content = make_report(ctx.db, r, fmt)
    import hashlib
    rid = new_id(); rel = f"{rid}.{fmt}"; d = config.reports_dir(); d.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8"); (d / rel).write_bytes(data)
    ctx.db.x("INSERT INTO reports(id,experiment_id,format,content_hash,size_bytes,relative_path,created_at) VALUES (?,?,?,?,?,?,?)", (rid, r["id"], fmt, hashlib.sha256(data).hexdigest(), len(data), rel, now_iso()))
    x = ctx.db.one("SELECT * FROM reports WHERE id=?", (rid,))
    return 201, {"id": x["id"], "experiment_id": x["experiment_id"], "format": fmt, "content_hash": x["content_hash"], "size_bytes": x["size_bytes"], "created_at": x["created_at"]}

@h("downloadReport")
def download_report(ctx):
    x = _get(ctx, "SELECT * FROM reports WHERE id=?", (pid(ctx, "report_id"),), "report")
    path = (config.reports_dir() / x["relative_path"]).resolve()
    if config.reports_dir().resolve() not in path.parents or not path.is_file(): raise ApiError("not_found", "report file not found")
    return "file", (path, {"json": "application/json", "md": "text/markdown", "html": "text/html"}[x["format"]], f"axiom-report-{x['experiment_id'][:8]}.{x['format']}")

# ===================================================================== findings / witnesses
@h("listFindings")
def list_findings(ctx):
    where, params = [], []
    for k, col in (("experiment_id", "f.experiment_id"), ("adapter_id", "f.adapter_id"), ("direction", "f.direction"), ("class", "f.class")):
        if ctx.q.get(k): where.append(f"{col}=?"); params.append(ctx.q[k])
    if "has_witness" in ctx.q:
        sub = "EXISTS (SELECT 1 FROM witnesses w WHERE w.finding_id=f.id)"; where.append(sub if ctx.q["has_witness"] else "NOT " + sub)
    order = sort_sql(ctx, {"created_at": "f.created_at", "ordinal": "c.ordinal"}, "created_at:desc")
    limit = ctx.q.get("limit", 50); off = _dec(ctx.q.get("cursor"))
    rows = _finding_rows(ctx, ("WHERE " + " AND ".join(where)) if where else "", params, order, limit + 1, off)
    return {"items": [_finding_summary(r) for r in rows[:limit]], "next_cursor": _enc(off + limit) if len(rows) > limit else None}

@h("getFinding")
def get_finding(ctx):
    fid = pid(ctx, "finding_id")
    rows = _finding_rows(ctx, "WHERE f.id=?", [fid], "ORDER BY f.id", 1, 0)
    if not rows: raise ApiError("not_found", "finding not found")
    d = _finding_summary(rows[0]); d["case"] = _case_detail(ctx, rows[0]["case_id"]); d["related_case_id"] = rows[0]["related_case_id"]
    d["witnesses"] = [B.witness_summary(w) for w in ctx.db.q("SELECT * FROM witnesses WHERE finding_id=? ORDER BY created_at", (fid,))]
    return d

def _witness_obj(ctx, wid: str) -> dict:
    w = _get(ctx, "SELECT * FROM witnesses WHERE id=?", (wid,), "witness")
    f, c, e, pv, ar, res = service._load_finding(ctx.db, w["finding_id"])
    ir = json.loads(w["minimized_policy_json"]) if w["minimized_policy_json"] else json.loads(pv["ir_json"])
    ms, ma = json.loads(w["minimized_state_json"]), json.loads(w["minimized_action_json"])
    _, trace = ORACLE.evaluate_with_trace(ir, ms, ma)
    d = B.witness_summary(w)
    d.update({"original": {"state": json.loads(c["state_json"]), "action": json.loads(c["action_json"])},
              "minimized": {"state": ms, "action": ma, "policy": json.loads(w["minimized_policy_json"]) if w["minimized_policy_json"] else None},
              "changes": json.loads(w["changes_json"]), "oracle_outcome": w["oracle_outcome"], "adapter_outcome": w["adapter_outcome"], "oracle_trace": trace,
              "size_components": json.loads(w["size_components_json"]), "evals_used": w["evals_used"], "wall_ms": w["wall_ms"], "config": json.loads(w["config_json"])})
    return d

@h("minimizeFinding")
def minimize_finding(ctx):
    fid = pid(ctx, "finding_id")
    wid = service.minimize_finding(ctx.db, ctx.pool, fid, ctx.body or {})
    return _witness_obj(ctx, wid)

@h("getWitness")
def get_witness(ctx): return _witness_obj(ctx, pid(ctx, "witness_id"))

@h("reproduceWitness")
def reproduce_witness(ctx):
    wid = pid(ctx, "witness_id"); service.reproduce_witness(ctx.db, ctx.pool, wid); return _witness_obj(ctx, wid)

# ===================================================================== benchmarks
@h("runBenchmark")
def run_benchmark(ctx):
    return ctx.bench.start(ctx, bool((ctx.body or {}).get("post_hoc")))

@h("listBenchmarkSuites")
def list_suites(ctx):
    order = sort_sql(ctx, {"created_at": "created_at"}, "created_at:desc")
    return paged(ctx, "SELECT * FROM benchmark_suites", [], order, lambda rows: [ctx.bench.suite_obj(r) for r in rows])

@h("getBenchmarkSuite")
def get_suite(ctx): return ctx.bench.suite_detail(_get(ctx, "SELECT * FROM benchmark_suites WHERE id=?", (pid(ctx, "suite_id"),), "benchmark suite"))

@h("cancelBenchmark")
def cancel_suite(ctx):
    r = _get(ctx, "SELECT * FROM benchmark_suites WHERE id=?", (pid(ctx, "suite_id"),), "benchmark suite")
    if r["status"] not in ("queued", "running"): raise ApiError("conflict", f"suite is {r['status']}")
    ctx.db.x("UPDATE benchmark_suites SET cancel_requested=1 WHERE id=?", (r["id"],))
    return 202, ctx.bench.suite_obj(ctx.db.one("SELECT * FROM benchmark_suites WHERE id=?", (r["id"],)))
