"""Benchmark runner (docs/EXPERIMENT_PROTOCOL.md): shared case streams, early-stop per fault, trials persisted, statistics computed from rows."""
from __future__ import annotations
import json, random, time
from collections import defaultdict
from .. import config
from ..adapters.builtin import all_builtins
from ..db.database import Database, jdumps, new_id, now_iso
from ..engine.util import code_revision
from ..errors import ApiError
from ..faults.catalog import FAULTS
from ..generate import CaseGenerator, case_seed
from ..generate.metamorphic import applicable, make_followup, violated
from ..ir.canonical import checksum
from ..minimize import Minimizer, case_size, reproduce
from ..oracle import Oracle
from . import manifest as M
from .stats import bootstrap_mean_ci, median, upper_bound_95

class BenchmarkService:
    def __init__(self, db: Database, pool, worker):
        self.db, self.pool, self.worker = db, pool, worker
        self.oracle = Oracle()
        self.builtins = all_builtins()

    # ------------------------------------------------------------------ API-facing
    def start(self, ctx, post_hoc: bool):
        ok, h, m = M.verify_manifest()
        if m is None: raise ApiError("benchmark_manifest_mismatch", "benchmarks/MANIFEST.json or MANIFEST.sha256 is missing; run scripts/freeze_benchmark.py")
        if not ok and not post_hoc: raise ApiError("benchmark_manifest_mismatch", "Manifest hash differs from benchmarks/MANIFEST.sha256. Results would be marked post hoc.")
        if self.worker.busy(): raise ApiError("conflict", "another experiment or benchmark is running")
        sid = new_id()
        total = len(M.POLICY_IDS) * len(m["strategies"]) * len(m["seeds"]) + len(M.POLICY_IDS) * len(m["ablation_a5"]["families"]) * len(m["ablation_a5"]["seeds"]) + 1
        self.db.x("INSERT INTO benchmark_suites(id,status,manifest_checksum,post_hoc,done,total,created_at) VALUES (?,?,?,?,?,?,?)", (sid, "queued", h, 0 if ok else 1, 0, total, now_iso()))
        self.worker.submit("benchmark", sid)
        return 202, self.suite_obj(self.db.one("SELECT * FROM benchmark_suites WHERE id=?", (sid,)))

    def suite_obj(self, r) -> dict:
        return {"id": r["id"], "status": r["status"], "manifest_checksum": r["manifest_checksum"], "post_hoc": bool(r["post_hoc"]), "done": r["done"], "total": r["total"], "error": r["error"],
                "created_at": r["created_at"], "completed_at": r["completed_at"]}

    def suite_detail(self, r) -> dict:
        db = self.db; sid = r["id"]
        d = self.suite_obj(r)
        mets = [{"key": x["key"], "label": x["label"], "value": json.loads(x["value_json"]), "unit": x["unit"], "status": x["status"], "post_hoc": bool(x["post_hoc"]), "computed_at": x["computed_at"],
                 "provenance": json.loads(x["provenance_json"])} for x in db.q("SELECT * FROM experiment_metrics WHERE suite_id=? ORDER BY rowid", (sid,))]
        by = {m["key"]: m for m in mets}
        d["metrics"] = mets
        d["tiers"] = (by.get("tier_detection") or {}).get("value") or []
        d["false_divergence"] = (by.get("false_divergence") or {}).get("value") or []
        # per-fault table straight from trials
        rows = db.q("""SELECT subject_id, tier, policy_id, feature_tags_json, strategy, budget, COUNT(*) seeds, SUM(status='detected') det FROM benchmark_trials
                       WHERE suite_id=? AND subject_kind='fault' AND strategy IN ('random','boundary','boundary_mr') GROUP BY subject_id, strategy, budget ORDER BY subject_id, strategy, budget""", (sid,))
        med = defaultdict(list)
        for t in db.q("SELECT subject_id, strategy, budget, first_divergence_case c FROM benchmark_trials WHERE suite_id=? AND subject_kind='fault' AND status='detected'", (sid,)): med[(t["subject_id"], t["strategy"], t["budget"])].append(t["c"])
        d["per_fault"] = [{"fault_id": x["subject_id"], "tier": x["tier"], "policy_id": x["policy_id"], "feature_tags": json.loads(x["feature_tags_json"]), "strategy": x["strategy"], "budget": x["budget"],
                           "detected_seeds": x["det"] or 0, "seeds": x["seeds"], "median_cases_to_first_divergence": median(med[(x["subject_id"], x["strategy"], x["budget"])])} for x in rows]
        return d

    # ------------------------------------------------------------------ execution
    def _cancelled(self, sid) -> bool:
        return bool(self.db.one("SELECT cancel_requested FROM benchmark_suites WHERE id=?", (sid,))["cancel_requested"])

    def run(self, sid: str) -> None:
        db = self.db
        try:
            ok, h, m = M.verify_manifest()
            db.x("UPDATE benchmark_suites SET status='running' WHERE id=?", (sid,))
            self._run(sid, m, h)
        except _Stop:
            db.x("UPDATE benchmark_suites SET status='cancelled', completed_at=? WHERE id=?", (now_iso(), sid))
            self._compute(sid, m)
        except Exception as e:
            db.x("UPDATE benchmark_suites SET status='failed', error=?, completed_at=? WHERE id=?", (f"{type(e).__name__}: {e}"[:500], now_iso(), sid))
            raise

    def _run(self, sid: str, m: dict, h: str) -> None:
        db = self.db; pols = M.load_policies(); done = 0
        def have(pid, strategy, seed) -> bool:        # units are inserted atomically, so a run interrupted by a restart can resume
            return db.one("SELECT 1 FROM benchmark_trials WHERE suite_id=? AND policy_id=? AND strategy=? AND seed=? LIMIT 1", (sid, pid, strategy, seed)) is not None
        for pid in M.POLICY_IDS:
            pol = pols[pid]; cs = checksum(pol)
            fsub = [("fault." + f["id"], f) for f in m["faults"] if f["policy_id"] == pid]
            vsub = [(v["id"], v) for v in m["variants"] if v["policy_id"] == pid]
            for strategy in m["strategies"]:
                for seed in m["seeds"]:
                    if self._cancelled(sid): raise _Stop()
                    if have(pid, strategy, seed):
                        done += 1; continue
                    res = self.stream(pol, cs, strategy, seed, [n for n, _ in fsub], [n for n, _ in vsub], max(m["budgets"]))
                    rows = []
                    for name, f in fsub:
                        first, ms = res["faults"][name]
                        for b in m["budgets"]:
                            hit = first is not None and first <= b
                            rows.append((new_id(), sid, None, f["id"], "fault", f["tier"], pid, jdumps(f["feature_tags"]), strategy, b, seed, first if hit else None, ms if hit else None, "detected" if hit else "not_detected"))
                    for name, v in vsub:
                        divs = res["variants"][name]
                        for b in m["budgets"]:
                            n = [d for d in divs if d <= b]
                            rows.append((new_id(), sid, None, name, "equivalent", None, pid, "[]", strategy, b, seed, n[0] if n else None, None, "detected" if n else "not_detected"))
                    with db.tx(): db.many("INSERT INTO benchmark_trials(id,suite_id,experiment_id,subject_id,subject_kind,tier,policy_id,feature_tags_json,strategy,budget,seed,first_divergence_case,first_divergence_ms,status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
                    done += 1; db.x("UPDATE benchmark_suites SET done=? WHERE id=?", (done, sid))
            # ---- A5: boundary generation with one family removed
            a5 = m["ablation_a5"]
            for fam in a5["families"]:
                for seed in a5["seeds"]:
                    if self._cancelled(sid): raise _Stop()
                    if have(pid, f"boundary-no-{fam}", seed):
                        done += 1; continue
                    fams = [x for x in a5["families"] if x != fam]
                    res = self.stream(pol, cs, "boundary", seed, [n for n, _ in fsub], [], a5["budget"], families=fams)
                    rows = []
                    for name, f in fsub:
                        first, ms = res["faults"][name]; hit = first is not None
                        rows.append((new_id(), sid, None, f["id"], "fault", f["tier"], pid, jdumps(f["feature_tags"]), f"boundary-no-{fam}", a5["budget"], seed, first, ms, "detected" if hit else "not_detected"))
                    with db.tx(): db.many("INSERT INTO benchmark_trials(id,suite_id,experiment_id,subject_id,subject_kind,tier,policy_id,feature_tags_json,strategy,budget,seed,first_divergence_case,first_divergence_ms,status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
                    done += 1; db.x("UPDATE benchmark_suites SET done=? WHERE id=?", (done, sid))
        self._a3(sid, m, pols)
        done += 1; db.x("UPDATE benchmark_suites SET done=? WHERE id=?", (done, sid))
        self._compute(sid, m)
        db.x("UPDATE benchmark_suites SET status='completed', completed_at=? WHERE id=?", (now_iso(), sid))

    def stream(self, pol, cs, strategy, seed, fault_names: list[str], variant_names: list[str], max_budget: int, families=None) -> dict:
        gen = CaseGenerator(pol, "random" if strategy == "random" else "boundary", seed, families)
        mr_info = applicable(pol); mr_active = [k for k, v in mr_info.items() if v["applicable"]] if strategy == "boundary_mr" else []
        adapters = {n: self.builtins[n] for n in fault_names + variant_names}
        first: dict[str, tuple[int | None, int | None]] = {n: (None, None) for n in fault_names}
        vdivs: dict[str, list[int]] = {n: [] for n in variant_names}
        active = list(fault_names); t0 = time.perf_counter()
        last_base = None; base_i = 0; cursor = 0
        for ordinal in range(1, max_budget + 1):
            pol_used, cs_used, mr_id = pol, cs, None
            fu = None
            if mr_active and last_base is not None and ordinal % 3 == 0:
                mr_id = mr_active[cursor % len(mr_active)]; cursor += 1
                fu = make_followup(mr_id, mr_info[mr_id], pol, last_base["state"], last_base["action"], random.Random(case_seed(seed, 10**9 + ordinal)))
            if fu is not None: pol_used, state, action = fu; cs_used = cs if pol_used is pol else checksum(pol_used)
            else: mr_id = None; base_i += 1; state, action = gen.case(base_i)
            od = self.oracle.evaluate(pol_used, state, action)
            if mr_id and last_base is not None and violated(mr_id, last_base["oracle"], od):
                raise RuntimeError(f"oracle violated {mr_id} (seed {seed}, ordinal {ordinal})")
            outs = {}
            still = []
            for n in active:
                o = adapters[n].evaluate(pol_used, cs_used, state, action).outcome; outs[n] = o
                hit = o != od and o != "ERROR"
                if not hit and mr_id and last_base is not None and o != "ERROR":
                    b = last_base["outs"].get(n)
                    hit = b in ("ALLOW", "DENY") and violated(mr_id, b, o)
                if hit: first[n] = (ordinal, int((time.perf_counter() - t0) * 1000))
                else: still.append(n)
            active = still
            for n in variant_names:
                o = adapters[n].evaluate(pol_used, cs_used, state, action).outcome; outs[n] = o
                if o != od: vdivs[n].append(ordinal)
            if fu is None: last_base = {"state": state, "action": action, "outs": outs, "oracle": od}
        return {"faults": first, "variants": vdivs}

    # ---- A3: minimization on witnesses of each fault (boundary, seed 1)
    def _a3(self, sid, m, pols):
        db = self.db; recs = []
        if db.one("SELECT 1 FROM experiment_metrics WHERE suite_id=? AND key='ablation_a3_minimization_raw'", (sid,)): return
        for f in m["faults"]:
            pol = pols[f["policy_id"]]; cs = checksum(pol); ad = self.builtins["fault." + f["id"]]
            gen = CaseGenerator(pol, "boundary", 1)
            for i in range(1, 10001):
                s, a = gen.case(i); od = self.oracle.evaluate(pol, s, a); r = ad.evaluate(pol, cs, s, a).outcome
                if r != od: break
            else: continue
            mz = Minimizer(pol, lambda p, S, A: self.oracle.evaluate(p, S, A), lambda p, S, A: ad.evaluate(p, checksum(p), S, A).outcome, (od, r))
            out = mz.run(s, a)
            def once(): return self.oracle.evaluate(pol, out["state"], out["action"]) != ad.evaluate(pol, cs, out["state"], out["action"]).outcome
            recs.append({"fault": f["id"], "size_before": out["size_before"]["size"], "size_after": out["size_after"]["size"], "evals": out["evals_used"], "wall_ms": out["wall_ms"],
                         "minimality": out["minimality"], "reproduction": reproduce(once)})
        self._a3_rows = recs
        db.x("INSERT INTO experiment_metrics(id,experiment_id,suite_id,key,label,value_json,unit,status,post_hoc,computed_at,provenance_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
             (new_id(), None, sid, "ablation_a3_minimization_raw", "A3 raw minimization records", jdumps(recs), None, "measured", int(db.one("SELECT post_hoc FROM benchmark_suites WHERE id=?", (sid,))["post_hoc"]), now_iso(), jdumps({"suite_id": sid})))

    # ------------------------------------------------------------------ statistics (from persisted trials only)
    def _compute(self, sid: str, m: dict) -> None:
        db = self.db; ts = now_iso(); suite = db.one("SELECT * FROM benchmark_suites WHERE id=?", (sid,)); ph = int(suite["post_hoc"])
        prov = {"suite_id": sid, "manifest_checksum": suite["manifest_checksum"], "code_revision": code_revision()}
        def put(key, label, value, status="measured", unit=None):
            db.x("DELETE FROM experiment_metrics WHERE suite_id=? AND key=?", (sid, key))
            db.x("INSERT INTO experiment_metrics(id,experiment_id,suite_id,key,label,value_json,unit,status,post_hoc,computed_at,provenance_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (new_id(), None, sid, key, label, jdumps(value), unit, status, ph, ts if status == "measured" else None, jdumps(prov)))
        trials = db.q("SELECT * FROM benchmark_trials WHERE suite_id=? AND subject_kind='fault' AND strategy IN ('random','boundary','boundary_mr')", (sid,))
        if not trials:
            for k, l in (("tier_detection", "Detection rate by tier"), ("false_divergence", "False divergence on equivalent variants")): put(k, l, [], "not_measured")
            return
        # p(fault, strategy, budget) = detected seeds / seeds
        agg: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
        meta = {}
        for t in trials:
            k = (t["subject_id"], t["strategy"], t["budget"]); agg[k][1] += 1; agg[k][0] += t["status"] == "detected"; meta[t["subject_id"]] = t["tier"]
        p = {k: v[0] / v[1] for k, v in agg.items()}
        tiers = []
        for tier in ("T1", "T2", "T3"):
            for strat in m["strategies"]:
                for b in m["budgets"]:
                    vals = [p[(f, strat, b)] for f in meta if meta[f] == tier and (f, strat, b) in p]
                    mean, lo, hi = bootstrap_mean_ci(vals, m["bootstrap"]["resamples"], m["bootstrap"]["rng_seed"])
                    tiers.append({"tier": tier, "strategy": strat, "budget": b, "mean_detection": mean, "ci_low": lo, "ci_high": hi})
        put("tier_detection", "Detection rate by tier (mean over faults of the share of seeds that detect; 95% bootstrap CI over faults)", tiers)
        # false divergence
        fd = []
        vt = db.q("SELECT strategy, budget, COUNT(*) trials, SUM(status='detected') divs FROM benchmark_trials WHERE suite_id=? AND subject_kind='equivalent' GROUP BY strategy, budget", (sid,))
        for r in vt: fd.append({"strategy": r["strategy"], "budget": r["budget"], "divergences": r["divs"] or 0, "trials": r["trials"], "upper_bound_95": upper_bound_95(r["divs"] or 0, r["trials"])})
        put("false_divergence", "Equivalent-variant trials with at least one divergence (variant x seed trials; one-sided 95% upper bound on the per-trial rate)", fd, "measured" if fd else "not_measured")
        # A1 / A2: paired differences over faults
        def paired(a, b, label, key):
            out = []
            for tier in ("T1", "T2", "T3"):
                for bu in m["budgets"]:
                    d = [p[(f, a, bu)] - p[(f, b, bu)] for f in meta if meta[f] == tier and (f, a, bu) in p and (f, b, bu) in p]
                    mean, lo, hi = bootstrap_mean_ci(d, m["bootstrap"]["resamples"], m["bootstrap"]["rng_seed"])
                    out.append({"tier": tier, "budget": bu, "mean_difference": mean, "ci_low": lo, "ci_high": hi, "faults": len(d)})
            put(key, label, out)
        paired("boundary", "random", "A1: boundary minus random detection (paired over faults)", "ablation_a1_boundary_vs_random")
        paired("boundary_mr", "boundary", "A2: boundary+metamorphic minus boundary detection (paired over faults; follow-ups consume budget)", "ablation_a2_metamorphic")
        # median cases to first divergence (budget 10000 trials)
        med = {}
        for strat in m["strategies"]:
            for tier in ("T1", "T2", "T3"):
                xs = [t["first_divergence_case"] for t in trials if t["strategy"] == strat and t["budget"] == max(m["budgets"]) and t["tier"] == tier and t["status"] == "detected"]
                med[f"{strat}/{tier}"] = {"median_cases": median(xs), "detected_trials": len(xs)}
        put("median_cases_to_first_divergence", "Median cases to first divergence (detected trials only)", med)
        # A3
        raw = db.one("SELECT value_json FROM experiment_metrics WHERE suite_id=? AND key='ablation_a3_minimization_raw'", (sid,))
        recs = json.loads(raw["value_json"]) if raw else []
        if recs:
            n = len(recs)
            put("ablation_a3_minimization", "A3: witness size with minimization (after) versus without (original case, before)",
                {"witnesses": n, "mean_size_before": sum(r["size_before"] for r in recs) / n, "mean_size_after": sum(r["size_after"] for r in recs) / n,
                 "mean_ratio": sum(r["size_after"] / r["size_before"] for r in recs if r["size_before"]) / n, "mean_evals": sum(r["evals"] for r in recs) / n,
                 "mean_wall_ms": sum(r["wall_ms"] for r in recs) / n, "reproduced_3_of_3": sum(r["reproduction"] == "reproduced" for r in recs), "one_minimal": sum(r["minimality"] == "one_minimal" for r in recs)})
        else: put("ablation_a3_minimization", "A3: minimization", None, "not_measured")
        # A4 is optional and non-deterministic: not executed
        put("ablation_a4_llm_scenarios", "A4: Groq-proposed scenarios (optional, non-deterministic; not part of the benchmark)", None, "not_measured")
        # A5: drop in detection when a family is disabled, over faults tagged with that family (seeds/budget from the manifest)
        a5 = m["ablation_a5"]; out = []
        for fam in a5["families"]:
            tagged = [f for f in m["faults"] if fam in f["feature_tags"]]
            full, ablated = [], []
            for f in tagged:
                bt = db.q("SELECT seed, first_divergence_case c FROM benchmark_trials WHERE suite_id=? AND subject_id=? AND strategy='boundary' AND budget=? AND seed IN (%s)" % ",".join("?" * len(a5["seeds"])), (sid, f["id"], max(m["budgets"]), *a5["seeds"]))
                full.append(sum(1 for r in bt if r["c"] is not None and r["c"] <= a5["budget"]) / max(1, len(a5["seeds"])))
                at = db.q("SELECT status FROM benchmark_trials WHERE suite_id=? AND subject_id=? AND strategy=?", (sid, f["id"], f"boundary-no-{fam}"))
                ablated.append(sum(1 for r in at if r["status"] == "detected") / max(1, len(at)) if at else None)
            pairs = [(a, b) for a, b in zip(full, ablated) if b is not None]
            out.append({"family_disabled": fam, "faults_tagged": len(tagged), "mean_detection_full": sum(a for a, _ in pairs) / len(pairs) if pairs else None,
                        "mean_detection_without_family": sum(b for _, b in pairs) / len(pairs) if pairs else None, "seeds": len(a5["seeds"]), "budget": a5["budget"]})
        put("ablation_a5_family_removal", "A5: detection with one boundary family disabled, over faults tagged with that family", out)

class _Stop(Exception): ...
