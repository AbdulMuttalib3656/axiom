"""Domain operations shared by the API, the worker and the benchmark runner."""
from __future__ import annotations
import json, time
from .. import config
from ..adapters.registry import AdapterPool
from ..db.database import Database, jdumps, new_id, now_iso
from ..errors import ApiError
from ..generate.metamorphic import MR_IDS, applicable
from ..ir.canonical import checksum, canonical_json
from ..ir.models import ops_used
from ..ir.validate import validate_case, validate_policy
from ..minimize import Minimizer, case_size, reproduce
from ..oracle import Oracle
from .executor import Executor, seed_metric_rows
from .util import code_revision

ORACLE = Oracle()

def adapter_compat_issue(arow, policy_ir: dict) -> str | None:
    """Reason an adapter cannot be used with a policy, or None."""
    if arow["kind"] == "builtin" and arow["category"] == "seeded_fault":
        from ..faults.catalog import BY_ID
        f = BY_ID.get(arow["name"][len("fault."):])
        if f and f.policy_id != policy_ir["policy_id"]: return f"fault adapter is defined for policy {f.policy_id}"
    man = json.loads(arow["manifest_json"]) if arow["manifest_json"] else None
    if man:
        if policy_ir["ir_version"] not in man.get("ir_versions", []): return f"adapter does not support IR version {policy_ir['ir_version']}"
        bad = sorted(set(man.get("unsupported_ops", [])) & set(ops_used(policy_ir)))
        if bad: return f"adapter does not support operations: {', '.join(bad)}"
    return None

# ---------------------------------------------------------------------------------- experiments
def create_experiment(db: Database, body: dict, reproduces: str | None = None) -> str:
    pv = db.one("SELECT * FROM policy_versions WHERE id=?", (body["policy_version_id"],))
    if not pv: raise ApiError("not_found", "policy version not found", [{"path": "policy_version_id", "issue": "unknown"}])
    ir = json.loads(pv["ir_json"])
    if body["case_budget"] > config.LIMITS["max_cases"]: raise ApiError("limit_exceeded", f"case_budget exceeds {config.LIMITS['max_cases']}", [{"path": "case_budget", "issue": "too large"}])
    if len(set(body["adapter_ids"])) != len(body["adapter_ids"]): raise ApiError("validation_error", "adapter_ids must be unique", [{"path": "adapter_ids", "issue": "duplicate"}])
    arows = []
    for i, aid in enumerate(body["adapter_ids"]):
        r = db.one("SELECT * FROM adapters WHERE id=?", (aid,))
        if not r: raise ApiError("not_found", "adapter not found", [{"path": f"adapter_ids[{i}]", "issue": "unknown"}])
        if not r["enabled"]: raise ApiError("validation_error", f"adapter {r['name']} is disabled", [{"path": f"adapter_ids[{i}]", "issue": "disabled"}])
        issue = adapter_compat_issue(r, ir)
        if issue: raise ApiError("validation_error", f"adapter {r['name']}: {issue}", [{"path": f"adapter_ids[{i}]", "issue": issue}])
        man = json.loads(r["manifest_json"]) if r["manifest_json"] else {}
        if man.get("side_effects") == "external_declared" and not body.get("acknowledge_external_side_effects"):
            raise ApiError("validation_error", f"adapter {r['name']} declares external side effects; acknowledge_external_side_effects must be true", [{"path": "acknowledge_external_side_effects", "issue": "required"}])
        arows.append(r)
    scen = body.get("supplied_scenarios") or []
    if len(scen) > body["case_budget"]: raise ApiError("validation_error", "supplied_scenarios exceed case_budget", [{"path": "supplied_scenarios", "issue": "too many"}])
    for i, sc in enumerate(scen):
        iss = validate_case(ir, sc["state"], sc["action"])
        if iss: raise ApiError("validation_error", "supplied scenario is invalid", [{"path": f"supplied_scenarios[{i}].{x['path']}", "issue": x["message"]} for x in iss[:10]])
    gen = body.get("generation") or {}
    for m in gen.get("metamorphic_relations", []):
        if m not in MR_IDS: raise ApiError("validation_error", f"unknown relation {m}", [{"path": "generation.metamorphic_relations", "issue": "unknown"}])
    mini = body.get("minimization") or {}
    if mini.get("enabled") and mini.get("max_seconds", 10) > config.LIMITS["minimizer_max_seconds"]: raise ApiError("limit_exceeded", "minimizer budget too large")
    cfg = {k: body[k] for k in ("generation", "minimization", "per_call_timeout_ms", "supplied_scenarios") if k in body}
    cfg.setdefault("generation", {}); cfg.setdefault("minimization", {"enabled": False})
    eid = new_id()
    with db.tx():
        db.x("INSERT INTO experiments(id,name,policy_version_id,strategy,seed,case_budget,config_json,config_checksum,status,axiom_version,code_revision,protocol_version,ack_external_side_effects,reproduces_experiment_id,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (eid, body["name"], pv["id"], body["strategy"], body["seed"], body["case_budget"], jdumps(cfg), checksum(cfg), "queued", config.VERSION, code_revision(), config.ADAPTER_PROTOCOL,
              1 if body.get("acknowledge_external_side_effects") else 0, reproduces, now_iso()))
        for r in arows: db.x("INSERT INTO experiment_adapters(experiment_id, adapter_id) VALUES (?,?)", (eid, r["id"]))
        seed_metric_rows(db, eid)
    return eid

def experiment_request_from_row(db: Database, row) -> dict:
    cfg = json.loads(row["config_json"])
    body = {"name": row["name"], "policy_version_id": row["policy_version_id"], "adapter_ids": [r["adapter_id"] for r in db.q("SELECT adapter_id FROM experiment_adapters WHERE experiment_id=? ORDER BY adapter_id", (row["id"],))],
            "strategy": row["strategy"], "seed": row["seed"], "case_budget": row["case_budget"], "acknowledge_external_side_effects": bool(row["ack_external_side_effects"])}
    body.update(cfg)
    return body

# ---------------------------------------------------------------------------------- minimization
def _load_finding(db: Database, fid: str):
    f = db.one("SELECT * FROM findings WHERE id=?", (fid,))
    if not f: raise ApiError("not_found", "finding not found")
    c = db.one("SELECT * FROM experiment_cases WHERE id=?", (f["case_id"],))
    e = db.one("SELECT * FROM experiments WHERE id=?", (f["experiment_id"],))
    pv = db.one("SELECT * FROM policy_versions WHERE id=?", (e["policy_version_id"],))
    ar = db.one("SELECT * FROM adapters WHERE id=?", (f["adapter_id"],))
    res = db.one("SELECT * FROM adapter_results WHERE case_id=? AND adapter_id=?", (c["id"], ar["id"]))
    return f, c, e, pv, ar, res

def minimize_finding(db: Database, pool: AdapterPool, fid: str, opts: dict) -> str:
    f, c, e, pv, ar, res = _load_finding(db, fid)
    if f["class"] != "semantic_divergence": raise ApiError("conflict", "only semantic_divergence findings can be minimized in this version")
    if c["origin"] == "metamorphic": raise ApiError("conflict", "the case is a metamorphic follow-up; minimize the finding on its parent case instead")
    keep = ("strict_direction", "policy_shrink", "max_evals", "max_seconds")
    opts = {"strict_direction": True, "policy_shrink": False, "max_evals": 2000, "max_seconds": 10, **{k: v for k, v in (opts or {}).items() if k in keep}}
    if opts["max_evals"] > config.LIMITS["minimizer_max_evals"] or opts["max_seconds"] > config.LIMITS["minimizer_max_seconds"]: raise ApiError("limit_exceeded", "minimizer budget exceeds limits")
    cfgj = jdumps({k: opts[k] for k in sorted(opts)})
    prev = db.one("SELECT id FROM witnesses WHERE finding_id=? AND config_json=?", (fid, cfgj))
    if prev: return prev["id"]
    policy = json.loads(pv["ir_json"]); ad = pool.get(ar)
    def adapter_eval(p, S, A): return ad.evaluate(p, checksum(p), S, A).outcome
    m = Minimizer(policy, lambda p, S, A: ORACLE.evaluate(p, S, A), adapter_eval, (c["oracle_outcome"], res["outcome"]), opts["strict_direction"], opts["max_evals"], opts["max_seconds"])
    state, action = json.loads(c["state_json"]), json.loads(c["action_json"])
    try:
        out = m.run(state, action, bool(opts["policy_shrink"]))
    except ValueError as ex:
        raise ApiError("conflict", f"the case no longer reproduces the divergence: {ex}")
    pol_for_check = out["policy"] or policy
    def once() -> bool:
        o = ORACLE.evaluate(pol_for_check, out["state"], out["action"]); a = adapter_eval(pol_for_check, out["state"], out["action"])
        return o in ("ALLOW", "DENY") and a in ("ALLOW", "DENY") and o != a
    status = reproduce(once)
    o_out = ORACLE.evaluate(pol_for_check, out["state"], out["action"]); a_out = adapter_eval(pol_for_check, out["state"], out["action"])
    wid = new_id()
    with db.tx():
        db.x("INSERT INTO witnesses(id,finding_id,original_case_id,minimized_state_json,minimized_action_json,minimized_policy_json,changes_json,oracle_outcome,adapter_outcome,config_json,size_before,size_after,size_components_json,evals_used,wall_ms,minimality,reproduction_status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (wid, fid, c["id"], jdumps(out["state"]), jdumps(out["action"]), jdumps(out["policy"]) if out["policy"] else None, jdumps(out["changes"]), o_out, a_out, cfgj,
              out["size_before"]["size"], out["size_after"]["size"], jdumps({"before": out["size_before"], "after": out["size_after"]}), out["evals_used"], out["wall_ms"], out["minimality"], status, now_iso()))
        db.x("UPDATE findings SET reproducibility=? WHERE id=?", (status, fid))
    return wid

def reproduce_witness(db: Database, pool: AdapterPool, wid: str) -> None:
    w = db.one("SELECT * FROM witnesses WHERE id=?", (wid,))
    if not w: raise ApiError("not_found", "witness not found")
    f, c, e, pv, ar, res = _load_finding(db, w["finding_id"])
    policy = json.loads(w["minimized_policy_json"]) if w["minimized_policy_json"] else json.loads(pv["ir_json"])
    ad = pool.get(ar); S, A = json.loads(w["minimized_state_json"]), json.loads(w["minimized_action_json"])
    def once():
        o = ORACLE.evaluate(policy, S, A); a = ad.evaluate(policy, checksum(policy), S, A).outcome
        return a in ("ALLOW", "DENY") and o != a
    st = reproduce(once)
    db.x("UPDATE witnesses SET reproduction_status=? WHERE id=?", (st, wid)); db.x("UPDATE findings SET reproducibility=? WHERE id=?", (st, w["finding_id"]))

# ---------------------------------------------------------------------------------- single-case evaluation
def evaluate_case(db: Database, pool: AdapterPool, version_id: str, state, action, adapter_ids: list[str]) -> dict:
    pv = db.one("SELECT * FROM policy_versions WHERE id=?", (version_id,))
    if not pv: raise ApiError("not_found", "policy version not found")
    ir = json.loads(pv["ir_json"])
    iss = validate_case(ir, state, action)
    if iss: raise ApiError("validation_error", "state or action is invalid for this policy", [{"path": x["path"], "issue": x["message"]} for x in iss[:20]])
    t = time.perf_counter(); dec, trace = ORACLE.evaluate_with_trace(ir, state, action); odur = int((time.perf_counter() - t) * 1e6)
    out = []
    for aid in adapter_ids:
        r = db.one("SELECT * FROM adapters WHERE id=?", (aid,))
        if not r: raise ApiError("not_found", "adapter not found", [{"path": "adapter_ids", "issue": "unknown"}])
        if not r["enabled"]: raise ApiError("validation_error", f"adapter {r['name']} is disabled")
        issue = adapter_compat_issue(r, ir)
        if issue: raise ApiError("validation_error", f"adapter {r['name']}: {issue}")
        man = json.loads(r["manifest_json"]) if r["manifest_json"] else {}
        if man.get("side_effects") == "external_declared": raise ApiError("validation_error", f"adapter {r['name']} declares external side effects; use an experiment with acknowledgement")
        ad = pool.get(r); lerr = ad.load(ir, pv["checksum"])
        resp = lerr if lerr else ad.evaluate(ir, pv["checksum"], state, action)
        out.append({"adapter_id": aid, "adapter_name": r["name"], "outcome": resp.outcome, "error_kind": resp.error_kind, "error_message": resp.error_message, "duration_us": resp.duration_us,
                    "diverges": resp.outcome in ("ALLOW", "DENY") and resp.outcome != dec, "metadata": resp.metadata or {}})
    return {"oracle": {"outcome": dec, "trace": trace, "duration_us": odur}, "adapters": out}
