# AXIOM — Benchmark Specification (NORMATIVE)

The benchmark is independent of any external project. It consists of three policies, independently authored seeded faults, verified equivalent implementations, fixed seeds and a frozen manifest. Statistical procedure and claims: `EXPERIMENT_PROTOCOL.md`.

## 1. Benchmark policies (files in `examples/policies/`)
| # | Domain | `policy_id` | Semantics exercised |
|---|---|---|---|
| 1 | Financial transfer authorization | `transfer-v1` | verified-recipient fact; per-transfer limit (`<=`); **rolling 24 h aggregate** (`sum` over events with a half-open window); approval above a threshold with subject+resource binding and `[valid_from, valid_until)` validity; forbid rules (frozen account; optional risk score with absence semantics) |
| 2 | Sensitive data and tool access | `data-access-v1` | principal role (enum) and resource classification (enum) combined with `and`/`or`; explicit purpose parameter; bound approvals of different kinds per classification; session freshness window; two action types (`read_data`, `export_data`) with different binding sets; unconditional forbid for suspended accounts |
| 3 | Production action authorization | `deploy-v1` | target environment (enum) restriction; **ordering/prerequisite** (`seq`: review before build for the same resource); **count aggregate** with half-open window (`< 3` per hour); resource-only approval binding for production; change-freeze forbid |

Two further example policies are not part of the benchmark: `read-small-v1` (tiny, exhaustively enumerable smoke policy) and `absence-v1` (pins down absent-field semantics). Each policy has a conformance vector file in `conformance/` (transfer 29, data-access 30, deploy 18, absence 11 = 88 vectors).

## 2. Seeded faults
* Minimum 36 faults: 12 per tier (T1 operator, T2 state-dependent, T3 rare-condition; definitions in `EXPERIMENT_PROTOCOL.md` §2), 4 per tier per policy.
* Each fault is a faulty adapter derived from `ref_vm` or `ref_sql` by fault-injection code in `axiom/faults/`.
* **Independent authorship:** fault definitions are written from the fault catalogue and the policy semantics, not from generator code or generator outputs; they are committed to the manifest before any generator tuning or benchmark run. The author must not consult boundary-target enumeration code while authoring faults; the order is visible in the commit history.
* Admission requires **detectability**: exhaustive enumeration of the policy's small domain finds a distinguishing point. Equivalent mutants are listed in `benchmarks/excluded_equivalent_mutants.json`, not benchmarked.
* Every fault has `feature_tags` (`numeric`, `aggregate`, `temporal`, `approval`, `ordering`, `binding`, `boolean`, `absence`) used by ablation A5.

## 3. Equivalent implementations
At least 5 per policy (15+): semantics-preserving transformations produced by independent transform code (`INDEPENDENCE.md` §5) applied to `ref_vm` and `ref_sql`, each checked by exhaustive agreement on the small domain. A divergence on any equivalent variant is triaged (transform, oracle or adapter bug) and reported with its verdict; it is never silently dropped.

## 4. Frozen manifest
`benchmarks/MANIFEST.json` lists policies (with checksums), faults, variants, seeds 1–30, strategies, budgets 100/1000/10000, and the attribution map for A5. `benchmarks/MANIFEST.sha256` holds its hash. Both are written before the first benchmark run. The runner refuses to run on a hash mismatch unless `post_hoc` is set, in which case every output is labelled post hoc. Do not tune cases, faults or seeds after observing outcomes. Amendments are appended, dated, to `benchmarks/AMENDMENTS.md`.

## 5. Recorded per trial
Policy version checksum, seed, strategy, budget, generated case, oracle result, adapter result, divergence, witness (if minimized), timing, code revision.

## 6. Required verifications (each must be proved by executed tests, not documentation)
| # | Scenario | Evidence that must exist |
|---|---|---|
| 1 | Correct equivalent implementations | zero divergences for all equivalent variants on all three policies across the benchmark seeds (experiment tests and the benchmark run) |
| 2 | Intentionally divergent implementation | each admitted fault is detected by at least one strategy/budget in an exhaustive-domain check; golden-path run shows findings |
| 3 | Boundary conditions | vectors T01–T07, T12–T14, S12–S14, S20–S21, D15–D16 pass on all three paths; boundary generator hits every enumerated boundary target for each policy |
| 4 | Aggregation | vectors T15–T22 (sum), D13–D16 (count); seeded aggregate faults detected |
| 5 | Boolean combinations | vectors S04–S09, S16–S19 (and/or role/classification), A01–A11 (absence under `not`/`or`); T24–T26 |
| 6 | Ordering / prerequisites | vectors D02–D08 and seeded ordering faults |
| 7 | Temporal validity | approval windows T04–T07, S12–S14; session windows S20–S21; event windows T17–T19 |
| 8 | Resource binding | vectors T08, S10, S24, S29, D04, D11 and seeded binding faults |
| 9 | Reproducibility | same seed gives identical cases and outcomes (test); `reproduceExperiment` reports identical; `reproduceWitness` reports 3/3 |
| 10 | Witness minimization | property tests (`MINIMIZER_SPEC.md` §7); every seeded-fault finding minimizes to a valid, reproducible witness within budget or reports `budget_exhausted` |
| 11 | Missing Groq key | with `GROQ_API_KEY` unset: all core workflows pass; optional endpoints answer `503 provider_not_configured`; UI hides optional actions; `getProviderStatus` reports not configured |
| 12 | External adapter contract | an example external adapter (separate process) registers, passes `checkAdapter`, runs in an experiment, results are persisted; malformed, slow and crashing adapters produce `ERROR` findings; SSRF cases are rejected |
