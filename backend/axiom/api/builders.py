"""Row -> API object builders. Shapes follow contracts/openapi.yaml components.schemas."""
from __future__ import annotations
import json
from ..ir.canonical import canonical_json

def j(s): return json.loads(s) if s else None

def policy_obj(r) -> dict:
    return {"id": r["id"], "name": r["name"], "description": r["description"], "created_at": r["created_at"], "updated_at": r["updated_at"],
            "latest_version": r["latest"], "version_count": r["vc"], "experiment_count": r["ec"]}

def version_summary(r) -> dict:
    return {"id": r["id"], "policy_id": r["policy_id"], "version": r["version"], "checksum": r["checksum"], "ir_version": r["ir_version"], "rule_count": r["rule_count"],
            "ops_used": j(r["ops_used_json"]), "note": r["note"], "created_at": r["created_at"]}

def version_full(r) -> dict:
    d = version_summary(r); ir = json.loads(r["ir_json"]); d["ir"] = ir; d["canonical_json"] = canonical_json(ir); return d

def adapter_obj(r) -> dict:
    man = j(r["manifest_json"]); cfg = j(r["config_json"]) or {}
    caps = None
    if man:
        caps = {k: man[k] for k in ("ir_versions", "unsupported_ops", "deterministic", "side_effects", "policy_binding")}
    return {"id": r["id"], "name": r["name"], "version": r["version"], "kind": r["kind"], "category": r["category"], "enabled": bool(r["enabled"]), "health": r["health"],
            "last_check_at": r["last_check_at"], "description": r["description"], "capabilities": caps,
            "config": {k: cfg[k] for k in ("endpoint", "command", "working_dir", "auth_env_var", "timeout_ms") if k in cfg}, "created_at": r["created_at"]}

def adapter_health_row(r) -> dict:
    return {"id": r["id"], "name": r["name"], "kind": r["kind"], "category": r["category"], "enabled": bool(r["enabled"]), "health": r["health"], "last_check_at": r["last_check_at"]}

def exp_counts(db, r) -> dict:
    eid = r["id"]
    div = db.one("SELECT COUNT(DISTINCT case_id) c FROM findings WHERE experiment_id=? AND class='semantic_divergence'", (eid,))["c"]
    mrv = db.one("SELECT COUNT(*) c FROM findings WHERE experiment_id=? AND class='metamorphic_violation'", (eid,))["c"]
    wit = db.one("SELECT COUNT(*) c FROM witnesses w JOIN findings f ON f.id=w.finding_id WHERE f.experiment_id=?", (eid,))["c"]
    return {"cases": r["done_cases"], "divergences": div, "adapter_errors": r["adapter_error_count"], "metamorphic_violations": mrv, "witnesses": wit}

def exp_summary(db, r) -> dict:
    return {"id": r["id"], "name": r["name"], "policy_id": r["policy_id"], "policy_name": r["policy_name"], "policy_version": r["policy_version"], "status": r["status"], "strategy": r["strategy"],
            "seed": r["seed"], "case_budget": r["case_budget"], "counts": exp_counts(db, r), "created_at": r["created_at"], "completed_at": r["completed_at"]}

EXP_SQL = """SELECT e.*, p.id AS policy_id, p.name AS policy_name, v.version AS policy_version, v.checksum AS checksum FROM experiments e
             JOIN policy_versions v ON v.id=e.policy_version_id JOIN policies p ON p.id=v.policy_id"""

def reproduction_info(db, r):
    if not r["reproduces_experiment_id"]: return None
    if r["status"] != "completed": return {"identical": None, "differing_cases": 0}
    o = r["reproduces_experiment_id"]
    n = r["id"]
    row = db.one("""SELECT COUNT(*) c FROM experiment_cases a JOIN experiment_cases b ON a.ordinal=b.ordinal
                    WHERE a.experiment_id=? AND b.experiment_id=? AND (a.state_json<>b.state_json OR a.action_json<>b.action_json OR a.oracle_outcome<>b.oracle_outcome
                      OR EXISTS (SELECT 1 FROM adapter_results x JOIN adapter_results y ON y.adapter_id=x.adapter_id AND y.case_id=b.id WHERE x.case_id=a.id AND x.outcome<>y.outcome))""", (o, n))["c"]
    na = db.one("SELECT COUNT(*) c FROM experiment_cases WHERE experiment_id=?", (o,))["c"]; nb = db.one("SELECT COUNT(*) c FROM experiment_cases WHERE experiment_id=?", (n,))["c"]
    differing = row + abs(na - nb)
    return {"identical": differing == 0, "differing_cases": differing}

def experiment_obj(db, r) -> dict:
    d = exp_summary(db, r)
    ads = db.q("SELECT a.id, a.name, a.version, a.category FROM adapters a JOIN experiment_adapters ea ON ea.adapter_id=a.id WHERE ea.experiment_id=? ORDER BY a.name", (r["id"],))
    d.update({"policy_version_id": r["policy_version_id"], "checksum": r["checksum"], "adapters": [dict(x) for x in ads], "config": j(r["config_json"]), "partial": bool(r["partial"]), "error": r["error"],
              "axiom_version": r["axiom_version"], "code_revision": r["code_revision"], "reproduces_experiment_id": r["reproduces_experiment_id"], "reproduction": reproduction_info(db, r), "started_at": r["started_at"]})
    return d

def progress_obj(r, elapsed_ms: int) -> dict:
    return {"experiment_id": r["id"], "status": r["status"], "done": r["done_cases"], "total": r["case_budget"], "divergences": r["divergence_count"], "adapter_errors": r["adapter_error_count"],
            "elapsed_ms": elapsed_ms, "phase": r["phase"], "updated_at": r["completed_at"] or r["started_at"] or r["created_at"]}

def metric_obj(r) -> dict:
    return {"key": r["key"], "label": r["label"], "value": j(r["value_json"]), "unit": r["unit"], "status": r["status"], "post_hoc": bool(r["post_hoc"]), "computed_at": r["computed_at"], "provenance": j(r["provenance_json"]) or {}}

def witness_summary(r) -> dict:
    return {"id": r["id"], "finding_id": r["finding_id"], "size_before": r["size_before"], "size_after": r["size_after"], "minimality": r["minimality"],
            "reproduction_status": r["reproduction_status"], "has_policy_reduction": r["minimized_policy_json"] is not None, "created_at": r["created_at"]}
