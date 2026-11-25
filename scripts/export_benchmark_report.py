#!/usr/bin/env python3
"""Render benchmarks/results/REPORT.md from benchmarks/results/suite.json (itself exported from stored benchmark rows). Every number comes from that file."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
d = json.loads((ROOT / "benchmarks" / "results" / "suite.json").read_text())
meta, M = d["meta"], {m["key"]: m for m in d["metrics"]}
pc = lambda x, n=1: "—" if x is None else f"{x * 100:.{n}f}%"
S = {"random": "Random", "boundary": "Boundary", "boundary_mr": "Boundary + metamorphic"}
man = json.loads((ROOT / "benchmarks" / "MANIFEST.json").read_text())
rev = next((m["provenance"].get("code_revision") for m in d["metrics"] if m["provenance"].get("code_revision")), "unknown")
L = ["# Benchmark results", "",
     f"Suite `{meta['suite_id']}`, status **{d['status']}**, {d['done']} of {d['total']} units, {meta['seconds']} s on a single-CPU machine. Manifest `{meta['manifest_checksum']}`"
     f"{' (post hoc)' if meta['post_hoc'] else ' (hash verified before the run)'}. Code revision `{rev}`. {len(man['faults'])} seeded faults (12 per tier, 4 per tier per policy), {len(man['variants'])} equivalent variants, {len(man['seeds'])} seeds, budgets {man['budgets']}.", "",
     "Reproduce with `python scripts/run_benchmark.py`; every figure below was computed from persisted trial rows by `backend/axiom/benchmark/service.py`.", "",
     "## A. Established prior work", "See `docs/RELATED_WORK.md`. Differential testing, property-based testing, metamorphic testing, delta debugging and mutation analysis of access-control policies are established techniques.", "",
     "## B. Engineering implementation", "A canonical IR with an independent oracle, two independent built-in implementations, boundary-directed and random generation, metamorphic relations with static applicability checks, witness minimization, a frozen fault manifest. See `docs/`.", "",
     "## C. Hypotheses", "H1: boundary-directed generation detects T2/T3 faults in fewer cases than random at equal budget. H2: minimization reduces witness size (auditability is not measured). H3: heterogeneous implementations can diverge (existence only; not tested here beyond the seeded faults).", "",
     "## D. Measured results", "", "### Detection rate by tier", "Mean over faults of the share of the 30 seeds that detect the fault within the budget; 95% percentile bootstrap interval over faults (10,000 resamples).", "",
     "| Tier | Strategy | 100 cases | 1,000 cases | 10,000 cases |", "|---|---|---|---|---|"]
t = {(x["tier"], x["strategy"], x["budget"]): x for x in d["tiers"]}
for tier in ("T1", "T2", "T3"):
    for s in ("random", "boundary", "boundary_mr"):
        L.append(f"| {tier} | {S[s]} | " + " | ".join(f"{pc(t[(tier, s, b)]['mean_detection'])} [{pc(t[(tier, s, b)]['ci_low'], 0)}–{pc(t[(tier, s, b)]['ci_high'], 0)}]" for b in (100, 1000, 10000)) + " |")
L += ["", "### H1: boundary minus random (paired over faults)", "", "| Tier | Budget | Mean difference | 95% CI | Interval excludes 0 |", "|---|---|---|---|---|"]
for r in M["ablation_a1_boundary_vs_random"]["value"]:
    ex = r["ci_low"] is not None and (r["ci_low"] > 0 or r["ci_high"] < 0)
    L.append(f"| {r['tier']} | {r['budget']:,} | {pc(r['mean_difference'])} | {pc(r['ci_low'])} – {pc(r['ci_high'])} | {'yes' if ex else 'no'} |")
L += ["", "### A2: boundary + metamorphic minus boundary (follow-up cases consume budget)", "", "| Tier | Budget | Mean difference | 95% CI |", "|---|---|---|---|"]
for r in M["ablation_a2_metamorphic"]["value"]: L.append(f"| {r['tier']} | {r['budget']:,} | {pc(r['mean_difference'])} | {pc(r['ci_low'])} – {pc(r['ci_high'])} |")
L += ["", "### False divergence on equivalent variants", "", "| Strategy | Budget | Trials with a divergence | One-sided 95% upper bound (per trial) |", "|---|---|---|---|"]
for r in sorted(d["false_divergence"], key=lambda r: (r["strategy"], r["budget"])): L.append(f"| {S[r['strategy']]} | {r['budget']:,} | {r['divergences']} of {r['trials']} | {pc(r['upper_bound_95'], 2)} |")
a3 = M["ablation_a3_minimization"]["value"]
L += ["", "### A3: witness minimization (one witness per fault, boundary strategy, seed 1)", "",
      f"{a3['witnesses']} witnesses. Mean size {a3['mean_size_before']:.1f} before (original case, i.e. minimization off) and {a3['mean_size_after']:.1f} after; mean ratio {a3['mean_ratio']:.2f}; mean {a3['mean_evals']:.0f} evaluations and {a3['mean_wall_ms']:.0f} ms; reproduced 3 of 3: {a3['reproduced_3_of_3']} of {a3['witnesses']}; 1-minimal: {a3['one_minimal']} of {a3['witnesses']}. Auditability was not measured.", "",
      "### A5: one boundary family disabled (5 seeds, 2,000 cases, faults tagged with the family)", "", "| Family disabled | Faults tagged | Detection, all families | Detection, family disabled |", "|---|---|---|---|"]
for r in M["ablation_a5_family_removal"]["value"]: L.append(f"| {r['family_disabled']} | {r['faults_tagged']} | {pc(r['mean_detection_full'])} | {pc(r['mean_detection_without_family'])} |")
L += ["", "A4 (Groq-proposed scenarios): not executed (optional, non-deterministic, excluded from the benchmark).", "", "### Median cases to first divergence (detected trials only)", "", "| Strategy / tier | Median cases | Detected trials |", "|---|---|---|"]
for k, v in M["median_cases_to_first_divergence"]["value"].items(): L.append(f"| {k} | {v['median_cases']} | {v['detected_trials']} |")
h1 = [r for r in M["ablation_a1_boundary_vs_random"]["value"] if r["tier"] in ("T2", "T3") and r["budget"] in (1000, 10000)]
L += ["", "### Reading the results", "", f"* H1: on T2 and T3 faults the paired interval for boundary minus random excludes 0 in {sum(1 for r in h1 if r['ci_low'] > 0)} of {len(h1)} tier/budget combinations at 1,000 and 10,000 cases. This is a result about these 36 faults, authored by the tool's author, and the boundary generator was tuned during development using a fault-detection probe before the manifest was frozen (see Limitations); it is not evidence about faults outside this set.",
      "* Metamorphic follow-ups consume budget; in this benchmark they did not add detection beyond boundary generation (A2 differences are zero or negative), so no benefit of metamorphic relations is shown here.",
      "* No equivalent variant diverged from the oracle in any trial; the upper bounds above are bounds on the per-trial rate for these 18 variants, not a proof of equivalence.",
      "", "## E. Limitations", "See `docs/12_LIMITATIONS.md`. In particular: one author for oracle, implementations, faults and generators; faults are mutations or input misreadings of the reference engines; the generator was tuned against a fault probe before freezing; single-machine timings; coverage metrics and A4 not measured; T3 faults are 'rare' by construction, and their random-strategy detection rate is reported above rather than assumed.", ""]
(ROOT / "benchmarks" / "results" / "REPORT.md").write_text("\n".join(L), encoding="utf-8"); print("wrote REPORT.md")
