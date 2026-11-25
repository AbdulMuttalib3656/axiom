"""Differential executor: runs one experiment against the oracle and the selected adapters, persists raw evidence, classifies findings."""
from __future__ import annotations
import json, time
from .. import config
from ..adapters.registry import AdapterPool
from ..db.database import Database, jdumps, new_id, now_iso
from ..generate import CaseGenerator, case_seed
from ..generate.metamorphic import MR_IDS, applicable, make_followup, violated
from ..ir.canonical import checksum
from ..ir.models import ops_used
from ..oracle import Oracle
from .util import code_revision
import random

PROGRESS_EVERY = 50
FLUSH_EVERY = 100
MAX_AUTO_WITNESSES = 10
DEFAULT_WALL_SECONDS = 900

class Cancelled(Exception): ...

def direction(oracle_outcome: str, adapter_outcome: str) -> str:
    return "over_permissive" if adapter_outcome == "ALLOW" else "over_restrictive"

class Executor:
    def __init__(self, db: Database, pool: AdapterPool):
        self.db, self.pool, self.oracle = db, pool, Oracle()

    # -------------------------------------------------------------------------------------------
    def run(self, exp_id: str, minimizer_hook=None) -> None:
        db = self.db
        row = db.one("SELECT * FROM experiments WHERE id=?", (exp_id,))
        if row is None or row["status"] != "queued":
            return                                                       # cancelled or deleted while queued
        try:
            self._run(row, minimizer_hook)
        except Cancelled:
            # finish writing before publishing the terminal status (as the completed path does), so a client that sees
            # 'cancelled' can act on the experiment immediately, e.g. delete it, without racing the worker
            self._finalize_metrics(exp_id, row)
            db.x("UPDATE experiments SET status='cancelled', partial=1, phase=NULL, completed_at=? WHERE id=?", (now_iso(), exp_id))
        except Exception as e:                                           # recorded, never swallowed silently
            db.x("UPDATE experiments SET status='failed', partial=1, phase=NULL, error=?, completed_at=? WHERE id=?", (f"{type(e).__name__}: {e}"[:500], now_iso(), exp_id))
            raise

    def _cancelled(self, exp_id) -> bool:
        r = self.db.one("SELECT cancel_requested FROM experiments WHERE id=?", (exp_id,))
        return bool(r and r["cancel_requested"])

    def _run(self, row, minimizer_hook):
        db = self.db; exp_id = row["id"]
        pv = db.one("SELECT * FROM policy_versions WHERE id=?", (row["policy_version_id"],))
        ir = json.loads(pv["ir_json"]); cs = pv["checksum"]
        cfg = json.loads(row["config_json"])
        adapters_rows = db.q("SELECT a.* FROM adapters a JOIN experiment_adapters ea ON ea.adapter_id=a.id WHERE ea.experiment_id=? ORDER BY a.name", (exp_id,))
        adapters = []
        for r in adapters_rows:
            ad = self.pool.get(r)
            if r["kind"] != "builtin" and cfg.get("per_call_timeout_ms"): ad.timeout = cfg["per_call_timeout_ms"] / 1000
            adapters.append((r, ad))
        started = time.monotonic()
        db.x("UPDATE experiments SET status='running', phase='generating', started_at=?, code_revision=? WHERE id=?", (now_iso(), code_revision(), exp_id))
        # adapter snapshots (name, version, manifest, config without secrets)
        for r, ad in adapters:
            snap = {"name": r["name"], "version": r["version"], "kind": r["kind"], "category": r["category"], "manifest": json.loads(r["manifest_json"]) if r["manifest_json"] else None,
                    "config": {k: v for k, v in json.loads(r["config_json"]).items() if k != "token"}}
            db.x("UPDATE experiment_adapters SET snapshot_json=? WHERE experiment_id=? AND adapter_id=?", (jdumps(snap), exp_id, r["id"]))
            err = ad.load(ir, cs)
            if err is not None: raise RuntimeError(f"adapter {r['name']} failed to load policy: {err.error_message}")
        strategy, seed, budget = row["strategy"], row["seed"], row["case_budget"]
        gen_cfg = cfg.get("generation", {})
        fams = gen_cfg.get("boundary_families")
        gen = CaseGenerator(ir, "random" if strategy == "random" else "boundary", seed, fams)
        mr_info = applicable(ir)
        want = gen_cfg.get("metamorphic_relations") or (MR_IDS if strategy == "boundary_mr" else [])
        mr_active = [m for m in want if mr_info[m]["applicable"]] if strategy == "boundary_mr" else []
        supplied = cfg.get("supplied_scenarios") or []
        buf_cases, buf_results, buf_findings = [], [], []
        cnt = {"done": 0, "div": 0, "err": 0, "mrv": 0}
        last_base: dict | None = None
        base_i, mr_cursor = 0, 0
        wall_cap = min(cfg.get("max_wall_seconds", DEFAULT_WALL_SECONDS), config.LIMITS["max_wall_seconds"])
        db.x("UPDATE experiments SET phase='evaluating' WHERE id=?", (exp_id,))

        def flush():
            if not buf_cases: return
            with db.tx():
                db.many("INSERT INTO experiment_cases(id,experiment_id,ordinal,case_seed,origin,mr_id,parent_case_id,state_json,action_json,oracle_outcome,oracle_duration_us,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", buf_cases)
                db.many("INSERT INTO adapter_results(id,case_id,adapter_id,outcome,error_kind,error_message,duration_us,metadata_json) VALUES (?,?,?,?,?,?,?,?)", buf_results)
                db.many("INSERT OR IGNORE INTO findings(id,experiment_id,case_id,adapter_id,class,direction,mr_id,related_case_id,reproducibility,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)", buf_findings)
            buf_cases.clear(); buf_results.clear(); buf_findings.clear()

        def progress():
            db.x("UPDATE experiments SET done_cases=?, divergence_count=?, adapter_error_count=? WHERE id=?", (cnt["done"], cnt["div"], cnt["err"], exp_id))

        for ordinal in range(1, budget + 1):
            if (ordinal - 1) % 10 == 0 and (self._cancelled(exp_id) or time.monotonic() - started > wall_cap):
                flush(); progress()
                if time.monotonic() - started > wall_cap: db.x("UPDATE experiments SET partial=1, error=? WHERE id=?", (f"stopped at the {wall_cap}s wall-time limit", exp_id)); break
                raise Cancelled()
            policy_used, cs_used, parent_id, mr_id, origin = ir, cs, None, None, None
            if ordinal <= len(supplied):
                sc = supplied[ordinal - 1]; state, action, origin, cseed = sc["state"], sc["action"], "supplied", 0
            else:
                fu = None
                if mr_active and last_base is not None and ordinal % 3 == 0:
                    mr_id = mr_active[mr_cursor % len(mr_active)]; mr_cursor += 1
                    rng = random.Random(case_seed(seed, 10**9 + ordinal))
                    fu = make_followup(mr_id, mr_info[mr_id], ir, last_base["state"], last_base["action"], rng)
                if fu is not None:
                    policy_used, state, action = fu
                    cs_used = cs if policy_used is ir else checksum(policy_used)
                    origin, parent_id, cseed = "metamorphic", last_base["id"], case_seed(seed, 10**9 + ordinal)
                else:
                    mr_id = None; base_i += 1
                    state, action = gen.case(base_i); origin = "random" if strategy == "random" else "boundary"; cseed = case_seed(seed, base_i)
            cid = new_id()
            t = time.perf_counter(); od = self.oracle.evaluate(policy_used, state, action); odur = int((time.perf_counter() - t) * 1e6)
            now = now_iso()
            buf_cases.append((cid, exp_id, ordinal, cseed % (2**63), origin, mr_id, parent_id, jdumps(state), jdumps(action), od, odur, now))
            outcomes = {}
            case_div = False
            for r, ad in adapters:
                resp = ad.evaluate(policy_used, cs_used, state, action)
                outcomes[r["id"]] = resp.outcome
                buf_results.append((new_id(), cid, r["id"], resp.outcome, resp.error_kind, resp.error_message, resp.duration_us, jdumps(resp.metadata) if resp.metadata else None))
                if resp.outcome == "ERROR":
                    cnt["err"] += 1
                    buf_findings.append((new_id(), exp_id, cid, r["id"], "adapter_error", None, None, None, "not_checked", now))
                elif resp.outcome != od:
                    case_div = True
                    buf_findings.append((new_id(), exp_id, cid, r["id"], "semantic_divergence", direction(od, resp.outcome), None, None, "not_checked", now))
                if mr_id and last_base is not None and resp.outcome != "ERROR":
                    base_out = last_base["outcomes"].get(r["id"])
                    if base_out in ("ALLOW", "DENY") and violated(mr_id, base_out, resp.outcome):
                        cnt["mrv"] += 1
                        buf_findings.append((new_id(), exp_id, cid, r["id"], "metamorphic_violation", None, mr_id, parent_id, "not_checked", now))
            if mr_id and last_base is not None and violated(mr_id, last_base["oracle"], od):
                flush()
                raise RuntimeError(f"oracle violated metamorphic relation {mr_id} on case {ordinal}: this is an oracle or specification defect")
            if case_div: cnt["div"] += 1
            cnt["done"] += 1
            if origin in ("boundary", "random", "supplied"):
                last_base = {"id": cid, "state": state, "action": action, "outcomes": outcomes, "oracle": od}
            if len(buf_cases) >= FLUSH_EVERY: flush()
            if cnt["done"] % PROGRESS_EVERY == 0: progress()
        flush(); progress()
        # ---- minimization
        if cfg.get("minimization", {}).get("enabled") and minimizer_hook:
            db.x("UPDATE experiments SET phase='minimizing' WHERE id=?", (exp_id,))
            seen = set()
            for f in db.q("SELECT f.id, f.adapter_id, f.direction FROM findings f JOIN experiment_cases c ON c.id=f.case_id WHERE f.experiment_id=? AND f.class='semantic_divergence' ORDER BY c.ordinal", (exp_id,)):
                key = (f["adapter_id"], f["direction"])
                if key in seen or len(seen) >= MAX_AUTO_WITNESSES: continue
                seen.add(key)
                if self._cancelled(exp_id): raise Cancelled()
                try: minimizer_hook(f["id"], cfg["minimization"])
                except Exception as e: db.x("UPDATE experiments SET error=? WHERE id=?", (f"minimization failed for one finding: {e}"[:300], exp_id))
        db.x("UPDATE experiments SET phase='finalizing' WHERE id=?", (exp_id,))
        self._finalize_metrics(exp_id, row)
        db.x("UPDATE experiments SET status='completed', phase=NULL, completed_at=? WHERE id=?", (now_iso(), exp_id))

    # -------------------------------------------------------------------------------------------
    def _finalize_metrics(self, exp_id: str, row) -> None:
        db = self.db
        e = db.one("SELECT * FROM experiments WHERE id=?", (exp_id,))
        ts = now_iso()
        prov = {"experiment_id": exp_id, "seed": e["seed"]}
        n = e["done_cases"]
        def put(key, value, status="measured", unit=None):
            db.x("UPDATE experiment_metrics SET value_json=?, status=?, computed_at=?, unit=COALESCE(?,unit) WHERE experiment_id=? AND key=?", (jdumps(value), status, ts if status == "measured" else None, unit, exp_id, key))
        put("cases_total", n, "measured" if n else "not_measured")
        put("differing_cases", db.one("SELECT COUNT(DISTINCT case_id) c FROM findings WHERE experiment_id=? AND class='semantic_divergence'", (exp_id,))["c"], "measured" if n else "not_measured")
        put("adapter_errors", e["adapter_error_count"], "measured" if n else "not_measured")
        put("metamorphic_violations", db.one("SELECT COUNT(*) c FROM findings WHERE experiment_id=? AND class='metamorphic_violation'", (exp_id,))["c"], "measured" if n else "not_measured")
        wit = db.one("SELECT COUNT(*) c, AVG(CAST(size_after AS REAL)/NULLIF(size_before,0)) r FROM witnesses w JOIN findings f ON f.id=w.finding_id WHERE f.experiment_id=?", (exp_id,))
        put("witnesses", wit["c"], "measured" if n else "not_measured")
        put("mean_minimization_ratio", round(wit["r"], 4) if wit["r"] is not None else None, "measured" if wit["r"] is not None else "not_measured")
        first = {}
        for r in db.q("SELECT f.adapter_id, MIN(c.ordinal) o FROM findings f JOIN experiment_cases c ON c.id=f.case_id WHERE f.experiment_id=? AND f.class='semantic_divergence' GROUP BY f.adapter_id", (exp_id,)):
            first[r["adapter_id"]] = r["o"]
        names = {r["id"]: r["name"] for r in db.q("SELECT a.id, a.name FROM adapters a JOIN experiment_adapters ea ON ea.adapter_id=a.id WHERE ea.experiment_id=?", (exp_id,))}
        put("first_divergence_case", {names[k]: first.get(k) for k in names}, "measured" if n else "not_measured")
        med = {}
        for aid, nm in names.items():
            ds = [r[0] for r in db.q("SELECT duration_us FROM adapter_results ar JOIN experiment_cases c ON c.id=ar.case_id WHERE c.experiment_id=? AND ar.adapter_id=? ORDER BY duration_us", (exp_id, aid))]
            med[nm] = ds[len(ds) // 2] if ds else None
        put("median_adapter_duration_us", med, "measured" if n else "not_measured", "us")
        rep = db.one("SELECT COUNT(*) t, SUM(reproduction_status='reproduced') r FROM witnesses w JOIN findings f ON f.id=w.finding_id WHERE f.experiment_id=?", (exp_id,))
        put("witness_reproduction", {"reproduced": rep["r"] or 0, "total": rep["t"]}, "measured" if rep["t"] else "not_measured")

METRIC_DEFS = [
    ("cases_total", "Cases evaluated", None), ("differing_cases", "Cases where an adapter differs from the oracle", None), ("adapter_errors", "Adapter errors", None),
    ("metamorphic_violations", "Metamorphic relation violations", None), ("witnesses", "Witnesses", None), ("mean_minimization_ratio", "Mean minimization ratio (size after / before)", "ratio"),
    ("first_divergence_case", "First differing case per adapter", None), ("median_adapter_duration_us", "Median adapter call duration", "us"),
    ("witness_reproduction", "Witnesses reproduced 3 of 3", None),
    ("boundary_coverage", "Boundary target coverage", None), ("feature_coverage", "Policy feature coverage", None),
]

def seed_metric_rows(db: Database, exp_id: str) -> None:
    ts = now_iso()
    rows = []
    for key, label, unit in METRIC_DEFS:
        status = "not_measured" if key in ("boundary_coverage", "feature_coverage") else "configured"
        rows.append((new_id(), exp_id, None, key, label, "null", unit, status, 0, None, jdumps({"experiment_id": exp_id})))
    db.many("INSERT INTO experiment_metrics(id,experiment_id,suite_id,key,label,value_json,unit,status,post_hoc,computed_at,provenance_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
