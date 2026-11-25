# Benchmark results

Suite `d1eb0f02-ca3b-43f8-9748-e10670610fa8`, status **completed**, 361 of 361 units, 840.1 s on a single-CPU machine. Manifest `7095e578e23289ace1110550b462e2684829d9663dfff05b7e7fc3680d850012` (hash verified before the run). Code revision `24973d8cd69e`. 36 seeded faults (12 per tier, 4 per tier per policy), 18 equivalent variants, 30 seeds, budgets [100, 1000, 10000].

Reproduce with `python scripts/run_benchmark.py`; every figure below was computed from persisted trial rows by `backend/axiom/benchmark/service.py`.

## A. Established prior work
See `docs/RELATED_WORK.md`. Differential testing, property-based testing, metamorphic testing, delta debugging and mutation analysis of access-control policies are established techniques.

## B. Engineering implementation
A canonical IR with an independent oracle, two independent built-in implementations, boundary-directed and random generation, metamorphic relations with static applicability checks, witness minimization, a frozen fault manifest. See `docs/`.

## C. Hypotheses
H1: boundary-directed generation detects T2/T3 faults in fewer cases than random at equal budget. H2: minimization reduces witness size (auditability is not measured). H3: heterogeneous implementations can diverge (existence only; not tested here beyond the seeded faults).

## D. Measured results

### Detection rate by tier
Mean over faults of the share of the 30 seeds that detect the fault within the budget; 95% percentile bootstrap interval over faults (10,000 resamples).

| Tier | Strategy | 100 cases | 1,000 cases | 10,000 cases |
|---|---|---|---|---|
| T1 | Random | 24.4% [5%–47%] | 35.6% [11%–61%] | 46.4% [23%–70%] |
| T1 | Boundary | 65.3% [41%–88%] | 85.6% [69%–99%] | 99.7% [99%–100%] |
| T1 | Boundary + metamorphic | 62.5% [39%–84%] | 81.7% [63%–98%] | 99.7% [99%–100%] |
| T2 | Random | 16.9% [2%–37%] | 32.5% [12%–57%] | 57.5% [32%–82%] |
| T2 | Boundary | 49.4% [26%–72%] | 76.7% [62%–91%] | 99.7% [99%–100%] |
| T2 | Boundary + metamorphic | 44.7% [23%–67%] | 72.2% [55%–88%] | 98.1% [95%–100%] |
| T3 | Random | 0.0% [0%–0%] | 1.4% [0%–3%] | 9.2% [0%–22%] |
| T3 | Boundary | 37.5% [19%–58%] | 83.1% [68%–96%] | 99.4% [98%–100%] |
| T3 | Boundary + metamorphic | 33.3% [16%–54%] | 76.4% [60%–91%] | 99.2% [98%–100%] |

### H1: boundary minus random (paired over faults)

| Tier | Budget | Mean difference | 95% CI | Interval excludes 0 |
|---|---|---|---|---|
| T1 | 100 | 40.8% | 19.7% – 62.8% | yes |
| T1 | 1,000 | 50.0% | 25.3% – 75.3% | yes |
| T1 | 10,000 | 53.3% | 29.7% – 76.4% | yes |
| T2 | 100 | 32.5% | 13.1% – 52.8% | yes |
| T2 | 1,000 | 44.2% | 24.2% – 64.2% | yes |
| T2 | 10,000 | 42.2% | 17.5% – 67.8% | yes |
| T3 | 100 | 37.5% | 19.2% – 58.1% | yes |
| T3 | 1,000 | 81.7% | 66.7% – 94.2% | yes |
| T3 | 10,000 | 90.3% | 76.4% – 100.0% | yes |

### A2: boundary + metamorphic minus boundary (follow-up cases consume budget)

| Tier | Budget | Mean difference | 95% CI |
|---|---|---|---|
| T1 | 100 | -2.8% | -6.1% – 0.0% |
| T1 | 1,000 | -3.9% | -8.9% – 0.0% |
| T1 | 10,000 | 0.0% | 0.0% – 0.0% |
| T2 | 100 | -4.7% | -8.9% – -1.1% |
| T2 | 1,000 | -4.4% | -7.2% – -1.9% |
| T2 | 10,000 | -1.7% | -4.4% – 0.0% |
| T3 | 100 | -4.2% | -7.2% – -1.4% |
| T3 | 1,000 | -6.7% | -11.4% – -2.2% |
| T3 | 10,000 | -0.3% | -0.8% – 0.0% |

### False divergence on equivalent variants

| Strategy | Budget | Trials with a divergence | One-sided 95% upper bound (per trial) |
|---|---|---|---|
| Boundary | 100 | 0 of 540 | 0.55% |
| Boundary | 1,000 | 0 of 540 | 0.55% |
| Boundary | 10,000 | 0 of 540 | 0.55% |
| Boundary + metamorphic | 100 | 0 of 540 | 0.55% |
| Boundary + metamorphic | 1,000 | 0 of 540 | 0.55% |
| Boundary + metamorphic | 10,000 | 0 of 540 | 0.55% |
| Random | 100 | 0 of 540 | 0.55% |
| Random | 1,000 | 0 of 540 | 0.55% |
| Random | 10,000 | 0 of 540 | 0.55% |

### A3: witness minimization (one witness per fault, boundary strategy, seed 1)

36 witnesses. Mean size 14.1 before (original case, i.e. minimization off) and 6.7 after; mean ratio 0.48; mean 43 evaluations and 18 ms; reproduced 3 of 3: 36 of 36; 1-minimal: 36 of 36. Auditability was not measured.

### A5: one boundary family disabled (5 seeds, 2,000 cases, faults tagged with the family)

| Family disabled | Faults tagged | Detection, all families | Detection, family disabled |
|---|---|---|---|
| numeric | 6 | 100.0% | 16.7% |
| aggregate | 7 | 100.0% | 85.7% |
| temporal | 12 | 88.3% | 45.0% |
| approval | 14 | 78.6% | 74.3% |
| ordering | 4 | 100.0% | 100.0% |
| binding | 8 | 80.0% | 80.0% |

A4 (Groq-proposed scenarios): not executed (optional, non-deterministic, excluded from the benchmark).

### Median cases to first divergence (detected trials only)

| Strategy / tier | Median cases | Detected trials |
|---|---|---|
| random/T1 | 91 | 167 |
| random/T2 | 576 | 207 |
| random/T3 | 3705 | 33 |
| boundary/T1 | 29 | 359 |
| boundary/T2 | 104 | 359 |
| boundary/T3 | 202.0 | 358 |
| boundary_mr/T1 | 35 | 359 |
| boundary_mr/T2 | 139 | 353 |
| boundary_mr/T3 | 284 | 357 |

### Reading the results

* H1: on T2 and T3 faults the paired interval for boundary minus random excludes 0 in 4 of 4 tier/budget combinations at 1,000 and 10,000 cases. This is a result about these 36 faults, authored by the tool's author, and the boundary generator was tuned during development using a fault-detection probe before the manifest was frozen (see Limitations); it is not evidence about faults outside this set.
* Metamorphic follow-ups consume budget; in this benchmark they did not add detection beyond boundary generation (A2 differences are zero or negative), so no benefit of metamorphic relations is shown here.
* No equivalent variant diverged from the oracle in any trial; the upper bounds above are bounds on the per-trial rate for these 18 variants, not a proof of equivalence.

## E. Limitations
See `docs/12_LIMITATIONS.md`. In particular: one author for oracle, implementations, faults and generators; faults are mutations or input misreadings of the reference engines; the generator was tuned against a fault probe before freezing; single-machine timings; coverage metrics and A4 not measured; T3 faults are 'rare' by construction, and their random-strategy detection rate is reported above rather than assumed.
