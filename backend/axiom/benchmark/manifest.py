"""Frozen benchmark manifest: build (with admission checks), hash, verify (docs/08_BENCHMARK_SPECIFICATION.md section 4)."""
from __future__ import annotations
import json, time
from pathlib import Path
from .. import config
from ..adapters.builtin import all_builtins
from ..faults.catalog import FAULTS
from ..ir.canonical import canonical_json, checksum
from ..oracle import Oracle
from ..transforms.rewrites import VARIANTS
from .domains import DOMAINS
import hashlib

BENCH_DIR = config.ROOT / "benchmarks"
POLICY_IDS = ["transfer-v1", "data-access-v1", "deploy-v1"]
SEEDS = list(range(1, 31)); BUDGETS = [100, 1000, 10000]; STRATEGIES = ["random", "boundary", "boundary_mr"]
FAMILIES = ["numeric", "aggregate", "temporal", "approval", "ordering", "binding"]

def load_policies() -> dict[str, dict]:
    return {p: json.loads((config.ROOT / "examples" / "policies" / f"{p}.json").read_text(encoding="utf-8")) for p in POLICY_IDS}

def manifest_hash(manifest: dict) -> str:
    return hashlib.sha256(canonical_json(manifest).encode("utf-8")).hexdigest()

def verify_manifest() -> tuple[bool, str | None, dict | None]:
    mf, hf = BENCH_DIR / "MANIFEST.json", BENCH_DIR / "MANIFEST.sha256"
    if not mf.is_file() or not hf.is_file(): return False, None, None
    m = json.loads(mf.read_text(encoding="utf-8")); h = manifest_hash(m)
    return h == hf.read_text().strip().split()[0], h, m

def admit(progress=print) -> dict:
    """Exhaustive small-domain checks. Faults must be detectable; variants must agree with the oracle on the whole domain."""
    pols = load_policies(); oracle = Oracle(); builtins = all_builtins(); t0 = time.time()
    detectable, excluded, variant_checks, sizes = {}, [], [], {}
    for pid in POLICY_IDS:
        pol = pols[pid]; cs = checksum(pol)
        states = list(DOMAINS[pid]()); sizes[pid] = len(states)
        decisions = [oracle.evaluate(pol, s, a) for s, a in states]
        for f in [f for f in FAULTS if f.policy_id == pid]:
            ad = builtins["fault." + f.id]; found = False
            for (s, a), d in zip(states, decisions):
                if ad.evaluate(pol, cs, s, a).outcome != d: found = True; break
            detectable[f.id] = found
            if not found: excluded.append({"id": f.id, "reason": "no distinguishing point in the small domain (equivalent mutant on this domain)"})
            progress(f"fault {f.id}: {'detectable' if found else 'NOT detectable'}")
        for vid, eng, tr in VARIANTS:
            ad = builtins["equiv." + vid]; bad = 0
            for (s, a), d in zip(states, decisions):
                if ad.evaluate(pol, cs, s, a).outcome != d: bad += 1
            variant_checks.append({"variant": vid, "policy_id": pid, "domain_points": len(states), "disagreements": bad})
            progress(f"variant {vid} on {pid}: {bad} disagreements over {len(states)} points")
    manifest = {
        "manifest_version": 1, "ir_version": config.IR_VERSION, "policies": [{"policy_id": p, "checksum": checksum(pols[p]), "domain_points": sizes[p]} for p in POLICY_IDS],
        "faults": [{"id": f.id, "tier": f.tier, "policy_id": f.policy_id, "base": f.base, "feature_tags": list(f.feature_tags), "description": f.description, "detectable": detectable[f.id]} for f in FAULTS if detectable[f.id]],
        "variants": [{"id": f"equiv.{vid}", "engine": eng, "transforms": tr, "policy_id": pid, "verified_on_small_domain": True} for pid in POLICY_IDS for vid, eng, tr in VARIANTS],
        "seeds": SEEDS, "strategies": STRATEGIES, "budgets": BUDGETS, "ablation_a5": {"families": FAMILIES, "seeds": [1, 2, 3, 4, 5], "budget": 2000},
        "bootstrap": {"resamples": 10000, "rng_seed": 20260101}}
    bad = [v for v in variant_checks if v["disagreements"]]
    return {"manifest": manifest, "excluded": excluded, "variant_checks": variant_checks, "bad_variants": bad, "seconds": round(time.time() - t0, 1)}

def freeze(progress=print) -> dict:
    r = admit(progress)
    if r["bad_variants"]: raise RuntimeError(f"equivalent variants disagree with the oracle: {r['bad_variants']}")
    BENCH_DIR.mkdir(exist_ok=True); (BENCH_DIR / "small_domains").mkdir(exist_ok=True)
    (BENCH_DIR / "MANIFEST.json").write_text(json.dumps(r["manifest"], indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (BENCH_DIR / "MANIFEST.sha256").write_text(manifest_hash(r["manifest"]) + "  MANIFEST.json\n")
    (BENCH_DIR / "excluded_equivalent_mutants.json").write_text(json.dumps(r["excluded"], indent=1) + "\n")
    (BENCH_DIR / "variant_verification.json").write_text(json.dumps(r["variant_checks"], indent=1) + "\n")
    for p in POLICY_IDS:
        (BENCH_DIR / "small_domains" / f"{p}.json").write_text(json.dumps({"policy_id": p, "points": next(x["domain_points"] for x in r["manifest"]["policies"] if x["policy_id"] == p), "definition": "backend/axiom/benchmark/domains.py"}, indent=1) + "\n")
    if not (BENCH_DIR / "AMENDMENTS.md").exists(): (BENCH_DIR / "AMENDMENTS.md").write_text("# Amendments\n\nAppend-only, dated record of any change after the freeze. Results affected are marked post hoc.\n\n(none)\n")
    return r
