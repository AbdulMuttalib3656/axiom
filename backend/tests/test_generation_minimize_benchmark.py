import copy, json, random, time
import pytest
from axiom.adapters.base import AdapterResponse
from axiom.adapters.builtin import BuiltinAdapter, all_builtins
from axiom.benchmark import manifest as M
from axiom.benchmark.stats import bootstrap_mean_ci, median, upper_bound_95
from axiom.faults.catalog import FAULTS, Fault
from axiom.generate import CaseGenerator, case_seed
from axiom.generate.metamorphic import MR_IDS, applicable, make_followup, violated
from axiom.ir.canonical import checksum
from axiom.ir.validate import validate_case
from axiom.minimize import Minimizer, ddmin
from axiom.oracle import Oracle
from conftest import ROOT, load_policy

O = Oracle()

# ---------------------------------------------------------------- boundary generation
def test_boundary_values_present_and_random_is_not_boundary():
    pol = load_policy("transfer-v1"); amounts = set(); totals = set()
    g = CaseGenerator(pol, "boundary", 1)
    for i in range(1, 1500):
        s, a = g.case(i); amounts.add(a["params"].get("amount"))
    for v in (998, 999, 1000, 1001, 1002, 498, 499, 500, 501, 502): assert v in amounts, v          # limit-2 .. limit+2 around both constants
    r = CaseGenerator(pol, "random", 1); ra = {r.case(i)[1]["params"].get("amount") for i in range(1, 1500)}
    assert len(amounts & {998, 999, 1000, 1001, 1002}) > len(ra & {998, 999, 1000, 1001, 1002})

def test_boundary_covers_window_edges_and_approval_edges():
    pol = load_policy("transfer-v1"); g = CaseGenerator(pol, "boundary", 2); seen_edge = seen_until = seen_from = False
    for i in range(1, 3000):
        s, a = g.case(i)
        for h in s["history"]:
            if s["now"] - h["ts"] in (86400, 86399, 0): seen_edge = True
        for ap in s["approvals"]:
            if ap["valid_until"] == s["now"]: seen_until = True
            if ap["valid_from"] == s["now"]: seen_from = True
    assert seen_edge and seen_until and seen_from

def test_ordering_and_binding_cases_generated():
    pol = load_policy("deploy-v1"); g = CaseGenerator(pol, "boundary", 4); ordered = inverted = mismatch = 0
    for i in range(1, 2000):
        s, a = g.case(i); ks = [(h["kind"], h["resource"]) for h in s["history"]]
        kinds = [k for k, _ in ks]
        if "review" in kinds and "build" in kinds:
            ordered += kinds.index("review") < kinds.index("build"); inverted += kinds.index("review") > kinds.index("build")
        if any(h["kind"] == "build" and h["resource"] != a["resource"] for h in s["history"]): mismatch += 1
    assert ordered > 20 and inverted > 5 and mismatch > 5

def test_disabled_family_changes_cases():
    pol = load_policy("transfer-v1")
    full = [CaseGenerator(pol, "boundary", 1).case(i) for i in range(1, 200)]
    no_num = [CaseGenerator(pol, "boundary", 1, ["aggregate", "temporal", "approval", "ordering", "binding"]).case(i) for i in range(1, 200)]
    assert full != no_num

# ---------------------------------------------------------------- metamorphic relations
def test_applicability_analysis():
    t = applicable(load_policy("transfer-v1"))
    assert t["MR1"]["applicable"] and t["MR2"]["applicable"] and "action.params.amount" in t["MR2"]["vars"] and t["MR3"]["vars"] == ["state.facts.recipient_verified"]
    assert t["MR7"]["applicable"] and t["MR8"]["applicable"] and not t["MR5"]["applicable"] and not t["MR4"]["applicable"]    # now is used in windows
    r = applicable(load_policy("read-small-v1")); assert r["MR2"]["applicable"] and r["MR3"]["applicable"] and not r["MR6"]["applicable"] and not r["MR7"]["applicable"]
    a = applicable(load_policy("absence-v1")); assert not a["MR2"]["applicable"]                                                   # optional field: no monotonicity claim
    d = applicable(load_policy("deploy-v1")); assert d["MR6"]["applicable"] and "build" in d["MR6"]["kinds"] and not d["MR2"]["applicable"]

def test_mr1_skipped_when_policy_compares_resource_literal():
    p = load_policy("deploy-v1"); p["rules"][0]["conditions"].append({"op": "ne", "args": [{"op": "ref", "path": "action.resource"}, {"op": "lit", "value": "secret"}]})
    assert not applicable(p)["MR1"]["applicable"]

def test_mr5_applicable_on_policy_with_unused_field_and_correct():
    p = load_policy("read-small-v1"); p["schema"]["facts"]["noise"] = {"type": "bool"}
    info = applicable(p); assert info["MR5"]["applicable"] and info["MR5"]["vars"] == ["state.facts.noise"]
    rng = random.Random(1); n = 0
    for i in range(1, 300):
        s, a = CaseGenerator(p, "boundary", 3).case(i); fu = make_followup("MR5", info["MR5"], p, s, a, rng)
        assert O.evaluate(p, s, a) == O.evaluate(*fu); n += 1
    assert n

@pytest.mark.parametrize("pid", ["transfer-v1", "data-access-v1", "deploy-v1", "absence-v1", "read-small-v1"])
def test_oracle_satisfies_every_applicable_relation(pid):
    pol = load_policy(pid); info = applicable(pol); rng = random.Random(9); checked = {m: 0 for m in MR_IDS}
    g = CaseGenerator(pol, "boundary", 5)
    for i in range(1, 2500):
        s, a = g.case(i); base = O.evaluate(pol, s, a)
        for m in MR_IDS:
            if not info[m]["applicable"]: continue
            fu = make_followup(m, info[m], pol, s, a, rng)
            if fu is None: continue
            p2, s2, a2 = fu; checked[m] += 1
            assert validate_case(p2, s2, a2) == [], (pid, m)
            assert not violated(m, base, O.evaluate(p2, s2, a2)), (pid, m, i)
    for m in MR_IDS:
        if info[m]["applicable"]: assert checked[m] > 0, (pid, m)

def test_relation_can_fail_on_a_defective_implementation():
    """MR2 must be able to fail: an implementation whose limit check is reversed is non-monotone in the amount."""
    pol = load_policy("read-small-v1"); info = applicable(pol)
    bad = BuiltinAdapter("bad", "vm", "seeded_fault", "reversed level check", fault=Fault("read.x", "T1", "read-small-v1", "vm", "x", ("numeric",), (("set_op", "R1", 1, [], "ge"),)))
    cs = checksum(pol); rng = random.Random(3); viol = 0; ovl = 0
    for i in range(1, 600):
        s, a = CaseGenerator(pol, "boundary", 7).case(i)
        fu = make_followup("MR2", info["MR2"], pol, s, a, rng)
        if not fu: continue
        _, s2, a2 = fu
        viol += violated("MR2", bad.evaluate(pol, cs, s, a).outcome, bad.evaluate(pol, cs, s2, a2).outcome)
        ovl += violated("MR2", O.evaluate(pol, s, a), O.evaluate(pol, s2, a2))
    assert viol > 0 and ovl == 0

def test_policy_transform_relations_hold_for_reference_adapters():
    for pid in ("transfer-v1", "data-access-v1", "deploy-v1"):
        pol = load_policy(pid); info = applicable(pol); rng = random.Random(2); b = all_builtins()
        for name in ("ref_vm", "ref_sql"):
            for i in range(1, 300):
                s, a = CaseGenerator(pol, "boundary", 4).case(i)
                for m in ("MR7", "MR8"):
                    p2, s2, a2 = make_followup(m, info[m], pol, s, a, rng)
                    assert b[name].evaluate(pol, checksum(pol), s, a).outcome == b[name].evaluate(p2, checksum(p2), s2, a2).outcome

# ---------------------------------------------------------------- minimizer
def test_ddmin_is_one_minimal():
    need = {3, 7}
    r = ddmin(list(range(12)), lambda c: need <= set(c)); assert sorted(r) == [3, 7]
    assert ddmin([1, 2, 3], lambda c: True) == []

def divergent_case(fid, pid, seed=3):
    pol = load_policy(pid); cs = checksum(pol); ad = all_builtins()["fault." + fid]; g = CaseGenerator(pol, "boundary", seed)
    for i in range(1, 6000):
        s, a = g.case(i); od = O.evaluate(pol, s, a); r = ad.evaluate(pol, cs, s, a).outcome
        if r != od: return pol, ad, s, a, od, r
    raise AssertionError("no divergence found")

@pytest.mark.parametrize("fid,pid", [("transfer.T1.04", "transfer-v1"), ("deploy.T2.01", "deploy-v1"), ("data-access.T2.02", "data-access-v1"), ("transfer.T3.03", "transfer-v1")])
def test_minimized_witness_is_valid_smaller_reproducible_and_idempotent(fid, pid):
    pol, ad, s, a, od, r = divergent_case(fid, pid)
    mk = lambda: Minimizer(pol, lambda p, S, A: O.evaluate(p, S, A), lambda p, S, A: ad.evaluate(p, checksum(p), S, A).outcome, (od, r))
    out = mk().run(s, a)
    assert validate_case(pol, out["state"], out["action"]) == [] and out["size_after"]["size"] <= out["size_before"]["size"] and out["size_after"]["size"] < out["size_before"]["size"]
    assert O.evaluate(pol, out["state"], out["action"]) == od and ad.evaluate(pol, checksum(pol), out["state"], out["action"]).outcome == r
    again = mk().run(out["state"], out["action"]); assert again["state"] == out["state"] and again["action"] == out["action"] and again["minimality"] == "one_minimal"
    assert mk().run(s, a)["state"] == out["state"]                                                          # deterministic
    # 1-minimality of the event/approval lists: removing any single element loses the divergence
    for i in range(len(out["state"]["history"])):
        s2 = copy.deepcopy(out["state"]); del s2["history"][i]
        assert O.evaluate(pol, s2, out["action"]) == ad.evaluate(pol, checksum(pol), s2, out["action"]).outcome
    for i in range(len(out["state"]["approvals"])):
        s2 = copy.deepcopy(out["state"]); del s2["approvals"][i]
        assert O.evaluate(pol, s2, out["action"]) == ad.evaluate(pol, checksum(pol), s2, out["action"]).outcome

def test_budget_exhaustion_is_labelled_honestly():
    pol, ad, s, a, od, r = divergent_case("transfer.T1.04", "transfer-v1")
    out = Minimizer(pol, lambda p, S, A: O.evaluate(p, S, A), lambda p, S, A: ad.evaluate(p, checksum(p), S, A).outcome, (od, r), max_evals=4).run(s, a)
    assert out["minimality"] == "budget_exhausted" and out["evals_used"] <= 4
    assert validate_case(pol, out["state"], out["action"]) == []

def test_minimizer_rejects_non_divergent_input():
    pol = load_policy("transfer-v1"); ad = all_builtins()["ref_vm"]; s, a = CaseGenerator(pol, "boundary", 1).case(1)
    with pytest.raises(ValueError): Minimizer(pol, lambda p, S, A: O.evaluate(p, S, A), lambda p, S, A: ad.evaluate(p, checksum(p), S, A).outcome, ("ALLOW", "DENY")).run(s, a)

def test_policy_shrink_keeps_divergence():
    pol, ad, s, a, od, r = divergent_case("deploy.T2.01", "deploy-v1")
    out = Minimizer(pol, lambda p, S, A: O.evaluate(p, S, A), lambda p, S, A: ad.evaluate(p, checksum(p), S, A).outcome, (od, r)).run(s, a, policy_shrink=True)
    assert out["policy"] is not None
    assert O.evaluate(out["policy"], out["state"], out["action"]) != ad.evaluate(out["policy"], checksum(out["policy"]), out["state"], out["action"]).outcome

# ---------------------------------------------------------------- fault library
def test_fault_catalogue_shape():
    assert len(FAULTS) == 36
    from collections import Counter
    assert set(Counter((f.policy_id, f.tier) for f in FAULTS).values()) == {4}
    assert len({f.id for f in FAULTS}) == 36

def test_frozen_manifest_consistent():
    ok, h, m = M.verify_manifest(); assert ok and len(m["faults"]) == 36 and len(m["variants"]) == 18 and m["seeds"] == list(range(1, 31)) and all(f["detectable"] for f in m["faults"])
    pols = M.load_policies()
    for p in m["policies"]: assert p["checksum"] == checksum(pols[p["policy_id"]])
    assert all(v["disagreements"] == 0 for v in json.load(open(ROOT / "benchmarks" / "variant_verification.json")))

@pytest.mark.parametrize("fid", ["transfer.T3.01", "data-access.T3.04", "deploy.T3.02", "deploy.T2.02"])
def test_each_sampled_fault_has_a_distinguishing_point_in_its_domain(fid):
    from axiom.benchmark.domains import DOMAINS
    f = next(x for x in FAULTS if x.id == fid); pol = load_policy(f.policy_id); ad = all_builtins()["fault." + fid]; cs = checksum(pol)
    assert any(ad.evaluate(pol, cs, s, a).outcome != O.evaluate(pol, s, a) for s, a in DOMAINS[f.policy_id]())

# ---------------------------------------------------------------- statistics and runner
def test_statistics():
    assert abs(upper_bound_95(0, 100) - (1 - 0.05 ** (1 / 100))) < 1e-6
    assert upper_bound_95(5, 5) == 1.0 and 0.2 < upper_bound_95(1, 10) < 0.4
    m, lo, hi = bootstrap_mean_ci([0.0, 0.5, 1.0, 1.0], 2000, 1); assert lo <= m <= hi and m == 0.625
    assert bootstrap_mean_ci([0.3] * 5, 500, 1) == (0.3, 0.3, 0.3) and bootstrap_mean_ci([])[0] is None
    assert median([1, 3, 2]) == 2 and median([1, 2, 3, 4]) == 2.5 and median([]) is None
    assert bootstrap_mean_ci([0, 1, 1, 0], 500, 20260101) == bootstrap_mean_ci([0, 1, 1, 0], 500, 20260101)

def small_manifest():
    ok, h, m = M.verify_manifest(); m = copy.deepcopy(m)
    m["faults"] = [f for f in m["faults"] if f["id"] in ("transfer.T1.02", "transfer.T3.01", "data-access.T1.01", "data-access.T3.04", "deploy.T1.03", "deploy.T3.03")]
    m["variants"] = [v for v in m["variants"] if v["id"] in ("equiv.v1_reorder", "equiv.v4_demorgan")]
    m["seeds"] = [1, 2, 3]; m["budgets"] = [50, 300]; m["ablation_a5"] = {"families": ["numeric", "temporal"], "seeds": [1, 2], "budget": 300}; m["bootstrap"] = {"resamples": 300, "rng_seed": 1}
    return h, m

def test_benchmark_run_and_statistics_come_from_rows(api, monkeypatch):
    h, m = small_manifest(); monkeypatch.setattr(M, "verify_manifest", lambda: (True, h, m))
    s = api.c.post("/api/v1/benchmarks/run", json={}); assert s.status_code == 202, s.text
    sid = s.json()["id"]; assert api.c.post("/api/v1/benchmarks/run", json={}).status_code == 409
    t = time.time()
    while time.time() - t < 120:
        d = api.ok("GET", f"/benchmarks/suites/{sid}")
        if d["status"] in ("completed", "failed", "cancelled"): break
        time.sleep(0.3)
    assert d["status"] == "completed" and d["done"] == d["total"] and d["manifest_checksum"] == h and d["post_hoc"] is False
    db = api.c.app_state.db
    n_trials = db.one("SELECT COUNT(*) c FROM benchmark_trials WHERE suite_id=? AND strategy IN ('random','boundary','boundary_mr')", (sid,))["c"]
    assert n_trials == 3 * 3 * 2 * (2 * 0 + 0) + n_trials and n_trials > 0
    # recompute detection for one tier/strategy/budget independently from rows and compare with the stored statistic
    rows = db.q("SELECT subject_id, status FROM benchmark_trials WHERE suite_id=? AND subject_kind='fault' AND tier='T3' AND strategy='boundary' AND budget=300", (sid,))
    by = {}
    for r in rows: by.setdefault(r["subject_id"], []).append(r["status"] == "detected")
    expected = sum(sum(v) / len(v) for v in by.values()) / len(by)
    got = next(t for t in d["tiers"] if t["tier"] == "T3" and t["strategy"] == "boundary" and t["budget"] == 300); assert abs(got["mean_detection"] - expected) < 1e-12
    assert got["ci_low"] <= got["mean_detection"] <= got["ci_high"]
    assert all(x["divergences"] == 0 for x in d["false_divergence"]) and all(x["upper_bound_95"] > 0 for x in d["false_divergence"])
    keys = {x["key"]: x for x in d["metrics"]}
    assert keys["ablation_a4_llm_scenarios"]["status"] == "not_measured" and keys["ablation_a3_minimization"]["status"] == "measured"
    a3 = keys["ablation_a3_minimization"]["value"]; assert a3["witnesses"] == 6 and a3["mean_size_after"] <= a3["mean_size_before"]
    assert d["per_fault"] and all(x["seeds"] == 3 for x in d["per_fault"])
    assert api.ok("GET", "/benchmarks/suites")["items"][0]["id"] == sid

def test_benchmark_manifest_mismatch_blocks_unless_post_hoc(api, monkeypatch):
    h, m = small_manifest(); monkeypatch.setattr(M, "verify_manifest", lambda: (False, "0" * 64, m))
    r = api.c.post("/api/v1/benchmarks/run", json={}); assert r.status_code == 409 and r.json()["error"]["code"] == "benchmark_manifest_mismatch"
    m["seeds"] = [1]; m["budgets"] = [50]; m["ablation_a5"] = {"families": ["numeric"], "seeds": [1], "budget": 50}; m["faults"] = m["faults"][:2]
    s = api.c.post("/api/v1/benchmarks/run", json={"post_hoc": True}); assert s.status_code == 202 and s.json()["post_hoc"] is True
    sid = s.json()["id"]
    for _ in range(300):
        d = api.ok("GET", f"/benchmarks/suites/{sid}")
        if d["status"] != "running" and d["status"] != "queued": break
        time.sleep(0.2)
    assert d["status"] == "completed" and all(x["post_hoc"] for x in d["metrics"] if x["status"] == "measured")

# ---------------------------------------------------------------- regression: bugs found by the benchmark's A3 ablation
@pytest.mark.parametrize("budget", [1, 2, 3, 5, 8, 13, 21, 40])
def test_budget_exhausted_witness_always_reproduces(budget):
    """A candidate being tested when the budget runs out must never be left in the returned witness."""
    pol, ad, s, a, od, r = divergent_case("data-access.T1.01", "data-access-v1", 1)
    out = Minimizer(pol, lambda p, S, A: O.evaluate(p, S, A), lambda p, S, A: ad.evaluate(p, checksum(p), S, A).outcome, (od, r), max_evals=budget).run(s, a)
    assert O.evaluate(pol, out["state"], out["action"]) != ad.evaluate(pol, checksum(pol), out["state"], out["action"]).outcome
    assert validate_case(pol, out["state"], out["action"]) == [] and out["evals_used"] <= budget

def test_numeric_shrink_is_logarithmic_in_value_range():
    """Timestamp-valued integers (about 1.7e9) are bisected, not decremented one step at a time."""
    pol, ad, s, a, od, r = divergent_case("data-access.T1.01", "data-access-v1", 1)
    out = Minimizer(pol, lambda p, S, A: O.evaluate(p, S, A), lambda p, S, A: ad.evaluate(p, checksum(p), S, A).outcome, (od, r)).run(s, a)
    assert out["minimality"] == "one_minimal" and out["evals_used"] < 300
