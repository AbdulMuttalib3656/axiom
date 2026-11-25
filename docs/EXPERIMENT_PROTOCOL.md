# AXIOM Experiment Protocol (NORMATIVE)

Everything here is pre-registered: it is fixed **before** the first benchmark run. Changing it afterwards requires a dated amendment in `benchmarks/AMENDMENTS.md` and marks every affected result `post_hoc`.

## 1. Units

Benchmark policies, fault independence rules, equivalent-variant counts and the twelve required verifications are in `08_BENCHMARK_SPECIFICATION.md`.


* **Fault** `f`: `{id, tier, policy_id, adapter_base, injection, description, feature_tags[], detectable: true}`. Each fault is one faulty adapter derived from `ref_vm` or `ref_sql` by fault-injection code in `axiom/faults/` that does not read generator code.
* **Equivalent variant** `e`: a semantics-preserving transformed implementation (see `INDEPENDENCE.md` §5).
* **Trial**: one (implementation, strategy, case budget `N`, seed `k`) run against the oracle.
* **Strategy**: `random` (uniform within declared schema bounds), `boundary` (boundary-directed), `boundary+mr` (boundary plus metamorphic follow-ups; follow-ups count toward `N`).

## 2. Fault catalogue (frozen)

Minimum: **36 faults**, 12 per tier, 4 per tier per benchmark policy (`transfer-v1`, `data-access-v1`, `deploy-v1`; see `08_BENCHMARK_SPECIFICATION.md`).

| Tier | Meaning | Examples (each instantiated per policy where it applies) |
|---|---|---|
| T1 operator | single-point operator/structure change | `<=`→`<`; `AND`→`OR`; drop one conjunct; drop a prerequisite; invert `seq` order; window `>`→`>=`; approval end inclusive |
| T2 state-dependent | wrong only when history/approvals have particular structure | sum over wrong event kind; count includes events outside window only when ≥ 2 present; `seq` adjacent-only instead of subsequence; approval binding ignores subject; stale `now` captured from first history event; forbid applied only when `risk_score` present |
| T3 rare-condition | reachable but with probability < 10⁻³ under `random` at N=1000 | bug only for one specific enum value combined with a boundary amount; wrong binding only when two approvals of the same kind exist; off-by-one only when the window contains exactly the maximum history length |

Admission rule: each fault must be **detectable** (distinguishing point exists in the small domain; see `INDEPENDENCE.md` §6). Equivalent mutants are excluded and listed in `benchmarks/excluded_equivalent_mutants.json` with the reason.

`benchmarks/MANIFEST.json` lists every fault/variant/policy/seed list/strategy/budget with its SHA-256; `benchmarks/MANIFEST.sha256` holds the manifest hash. The runner **refuses** to execute a benchmark suite if the recomputed hash differs, unless run with `--post-hoc`, which stamps all outputs `post_hoc`. Fault labels (tier, feature tags, detectable) are frozen in the manifest.

Honesty note recorded in all reports: faults are authored by the same party that builds the detector. T1 faults are expected to be detected by boundary generation at or near 100%; claims about generation strategy are made **only** from T2 and T3.

## 3. Budgets and seeds

`N ∈ {100, 1000, 10000}`. Seeds: `k = 1..30` per (implementation, strategy, N). Seed derivation: `case_seed = SHA-256(experiment_seed || ordinal)` truncated to 64 bits, Hypothesis run with `derandomize=False` but with explicit `seed`, database disabled. Same seed + same code revision + same manifest ⇒ identical cases (tested).

## 4. Metrics (all computed from persisted rows; nothing hand-entered)

**Primary 1 — detection.** For fault `f`, strategy `s`, budget `N`: `p̂(f,s,N) = (# seeds with ≥ 1 semantic_divergence among first N cases) / 30`. Per tier: mean of `p̂` over the tier's faults. CI: percentile bootstrap resampling **faults** (10,000 resamples, fixed RNG seed 20260101), 95%. Report also the per-fault values so no fault hides in an average. `adapter_error` trials are excluded and counted.

**Primary 2 — false divergence.** For each strategy and budget: the number of equivalent-variant trials (one variant × one seed) with at least one semantic divergence, out of all such trials, reported as raw counts plus the exact (Clopper–Pearson) one-sided 95% upper bound on the per-trial rate. Expected 0; any nonzero value triggers triage, is reported with its triage verdict, and is never removed from the totals.

**Secondary.** time-to-first-divergence (cases and wall ms; median and IQR over seeds), time-to-witness, witness size, minimization ratio, boundary-coverage (fraction of enumerated boundary targets exercised), policy-feature coverage (fraction of IR op kinds / rule ids exercised), cases explored, reproducibility rate (reproduced / divergences re-run).

## 5. Ablations (redefined to be measurable)

| ID | Comparison | Notes |
|---|---|---|
| A1 | `random` vs `boundary` | same N, same seeds, all faults, reported per tier |
| A2 | `boundary` vs `boundary+mr` | MR follow-ups count toward N; report extra *distinct* faults found only via `metamorphic_violation` |
| A3 | minimization on vs off | metrics: witness size, minimization ratio, evaluation count, wall time, reproduction rate; **no auditability claim** (see H2) |
| A4 | deterministic generators vs optional Groq-proposed scenarios | **non-deterministic and optional**: runs only if a Groq key is configured; scenarios are validated against the schema, judged by the oracle, and stored as `supplied` cases with provider, model id and prompt hash in the experiment configuration; results are flagged `non_deterministic`; excluded from primary metrics and from the zero-key reproducibility claim. The model never decides ALLOW/DENY or equivalence |
| A5 | disable one boundary family at a time: `numeric`, `aggregate`, `temporal`, `approval`, `ordering`, `binding` | uses each fault's frozen `feature_tags`; metric is the drop in `p̂` for faults tagged with the disabled family |

## 6. Hypotheses and what may be claimed

* **H1** (boundary-directed generation detects more T2/T3 faults than random at equal N). Claimed only if the CI of the difference excludes 0 on T2/T3.
* **H2** (minimization improves human auditability). **Not testable here.** The measurable proxy is witness size and minimization ratio. Reports must say "smaller witnesses", never "more auditable", unless a human study exists (none is in scope).
* **H3** (heterogeneous implementations can diverge while appearing to encode the same requirement). Supported only by existence examples from independently authored implementations; with only builder-authored ones the report must state this limitation.

Report sections are fixed: Prior art / Engineering / Hypotheses / Measured results / Limitations. Empty results sections say "not measured". The UI shows each metric with a state in `{configured, executed, measured, not_measured}` derived from DB rows (see `05_BACKEND_SCHEMA.md` `experiment_metrics.status`).
