# Benchmark

The frozen research benchmark: seeded faults and equivalent implementations run against each case-generation strategy.

| File | Content |
|---|---|
| `MANIFEST.json` | the three benchmark policies (`transfer-v1`, `data-access-v1`, `deploy-v1`) with checksums, 36 seeded faults (id, tier, feature tags), 18 equivalent variants, seeds 1–30, strategies, budgets 100 / 1,000 / 10,000 |
| `MANIFEST.sha256` | hash of the canonical manifest; the runner refuses to run on a mismatch unless the run is marked post hoc |
| `small_domains/<policy>.json` | finite value sets per field, used for exhaustive agreement checks |
| `excluded_equivalent_mutants.json`, `variant_verification.json` | mutants rejected as equivalent, and the proof that every equivalent variant agrees with the oracle |
| `AMENDMENTS.md` | dated, append-only record of any change after the freeze (none so far) |
| `results/suite.json`, `results/REPORT.md` | stored trial rows of the run, and the report computed from them |

Run it with `python scripts/run_benchmark.py` (or Results → Benchmarks in the UI) and regenerate the report with `python scripts/export_benchmark_report.py`. Design and rules: `docs/08_BENCHMARK_SPECIFICATION.md` and `docs/EXPERIMENT_PROTOCOL.md`.
