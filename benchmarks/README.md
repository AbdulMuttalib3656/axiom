# Benchmark Definitions

The implementing agent populates this directory **before the first benchmark run**:

* `MANIFEST.json` — the three benchmark policies (`transfer-v1`, `data-access-v1`, `deploy-v1`) with checksums, the faults (id, tier, feature tags, detectability), equivalent variants, seeds 1–30, strategies, budgets 100/1000/10000, and the attribution map for ablation A5.
* `MANIFEST.sha256` — hash of the canonical manifest; the runner refuses to run on a mismatch unless `post_hoc` is set.
* `small_domains/<policy>.json` — finite value sets per field for exhaustive enumeration.
* `excluded_equivalent_mutants.json` — mutants rejected as equivalent, with reasons.
* `AMENDMENTS.md` — dated, append-only record of any change after the freeze (results then marked post hoc).

Definitions and rules: `docs/08_BENCHMARK_SPECIFICATION.md` and `docs/EXPERIMENT_PROTOCOL.md`. Do not add fabricated result files. Do not tune faults or seeds after observing outcomes.
