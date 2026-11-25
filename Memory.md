# AXIOM Memory (build record)

Overall Status: COMPLETE — all phases passed their validation; documented limitations remain (browser rendering not inspected, Docker not tested, Groq not exercised live). Phase 13 and 14 evidence is at the end of this file.

Environment of the build: Linux sandbox, 1 CPU, 4 GB RAM, Python 3.12.3, Node 22, no browser installed, network limited to package registries (no Groq). The sandbox restarted several times during the build, which killed long background jobs; the benchmark runner was made resumable for that reason.

## Decisions and resolved contradictions (Phase 0)
1. `sqlite3` from the standard library with a numbered SQL migration instead of SQLAlchemy (simpler, no ORM dependency; same schema as docs/05).
2. Runtime case generation uses a seeded `random.Random` instead of Hypothesis (exact reproducibility across versions, ~10x faster for 10,000-case benchmark streams). Hypothesis is used in the test-suite (property tests).
3. Routes are registered from `contracts/openapi.yaml`, request bodies are validated against its schemas and, while tests run, every response is validated against its response schema. The served `/api/v1/openapi.json` is the contract file.
4. `findings.adapter_id` is NOT NULL, so an oracle that violates a metamorphic relation aborts the experiment (`failed`, explicit error) instead of creating an `oracle_inconsistency` finding; the enum value is reserved.
5. Spec said "wheelhouse/" for offline install: not shipped (wheels are platform-specific); runtime is offline, install needs pip once.
6. `keep_findings` option of experiment deletion was dropped from the contract (cascade delete only).
7. Faults are policy mutations and/or input misreadings applied to the reference engines (backend/axiom/faults), 36 in total (12 per tier, 4 per tier per policy).
8. Metamorphic relation MR7 permutes rules only; metamorphic violations are recorded but not minimized.
9. Spec said "structured rule editor": implemented as a JSON editor with live validation and a readable rule view.
10. Frontend API client is generated from the contract (`scripts/gen_client.py`).

## Phase record
| Phase | Status | Work | Evidence |
|---|---|---|---|
| 0 Requirements and architecture | complete | spec read and reconciled; decisions above; repository layout | this file |
| 1 Foundation | complete | config, structured JSON logging with redaction, error model, SQLite + migrations, `/health`, cross-platform start/setup scripts, test infrastructure | backend and frontend suites below |
| 2 Canonical IR | complete | JSON-schema + semantic validation (types, scopes, limits), canonical JSON, SHA-256 checksum | `backend/tests/test_ir.py` (21 invalid-policy cases, round-trip, limits) |
| 3 Oracle | complete | recursive tree interpreter with trace | all 88 conformance vectors; totality on generated cases |
| 4 Independent implementations | complete | A: bytecode compiler + stack VM; B: SQL compiled to SQLite; adapter interface, registry, built-ins, process/http adapters, timeouts, error handling | `test_oracle_and_paths.py`: 88 vectors on each path, tri-agreement (random, boundary, exhaustive small domains, Hypothesis), AST import-graph independence test, mutation-visibility test, no-dynamic-execution scan |
| 5 Differential execution | complete | executor persisting cases, adapter results, findings with direction, progress, cancellation, metrics, reproduction | `test_experiments.py` |
| 6 Generation and metamorphic | complete | boundary pools derived from the IR (limit-2..+2, window/approval edges, ordering hints, binding mismatches), six families, MR1–MR8 with static applicability | `test_generation_minimize_benchmark.py` (oracle satisfies every applicable relation over thousands of cases; a defective implementation violates MR2) |
| 7 Minimization and fault library | complete | ddmin + domain passes, bisecting numeric shrink, policy shrink, 36 faults, 18 equivalent variants, exhaustive admission (all 36 faults detectable, all variants agree with the oracle on the small domains) | property tests; `benchmarks/MANIFEST.json`, `variant_verification.json` |
| 8 Database and API | complete | 47 operations, pagination/sort/filter, error model, Host/Origin checks, restart recovery, reports | `test_api.py`, `test_experiments.py`, `test_alignment.py` |
| 9 Frontend | complete (see limitations) | nine pages on the generated client, no mock data, design tokens, WCAG contrast tests | `frontend/tests` (49 tests against the real backend), production build |
| 10 External adapter SDK | complete | protocol, example adapter (HTTP and stdio), registration, conformance check, SSRF and process safety | `test_adapters.py` (23 tests incl. misbehaving, slow, crashing, oversize adapters; link-local, rebinding, redirect) |
| 11 Security and full testing | complete | see `docs/11_SECURITY.md` mapping | `test_security.py` (15), plus adapter/API tests |
| 12 Benchmark and ablations | complete | frozen manifest, 361-unit run | `benchmarks/results/suite.json`, `REPORT.md` |
| 13 Final validation | complete | fresh extraction into a path containing a space, new virtualenv, install, 27 API checks, full regression suites | evidence/phase13_* |
| 14 Packaging | complete | `scripts/package.py` → AXIOM_READY.zip; contents scanned | below |

## Test results during development (evidence/)
* Backend: 170 passed (`evidence/backend_tests_dev.log`). Frontend: 49 passed in 3 files (`evidence/frontend_tests_dev.log`); `tsc --noEmit` clean.
* Frontend/backend alignment: 47 operations; `docs/FRONTEND_BACKEND_ALIGNMENT.md` (generated from the same table as the OpenAPI file) is checked by `test_alignment.py` and `frontend/tests/static.test.ts`.

## Issues found and fixed (chronological, with the test that now guards each)
* Test run hung: the expression schema used `oneOf`, which validates exponentially on deep expressions (a policy-bomb weakness). Rewrote it with `if/then` and added an iterative size/depth pre-check (`test_node_and_depth_limits`, `test_policy_bomb_nested_expression_is_rejected`).
* `allOf` with `additionalProperties:false` made response schemas unsatisfiable; schemas are merged (response validation in tests caught it).
* Deeply nested JSON bodies raised `RecursionError` and returned 500; now 400 (`test_deeply_nested_json_body_is_rejected_not_crashing`).
* Benchmark ablation A3 exposed two minimizer defects: a candidate under test when the budget ran out could remain in the returned witness (so a "budget exhausted" witness might not reproduce), and timestamp-valued integers were shrunk one step at a time, exhausting the budget. Fixed (restore on budget signal; bisecting numeric shrink) with regression tests (`test_budget_exhausted_witness_always_reproduces`, `test_numeric_shrink_is_logarithmic_in_value_range`); the benchmark was re-run at the fixed revision.
* Fault admission found `deploy.T2.02` undetectable on the first small-domain definition (the domain lacked a build for another resource); the domain was extended **before** the manifest was frozen.
* Sandbox restarts killed the first two benchmark runs; the runner now resumes finished units.

## Benchmark (Phase 12)
Run: suite `d1eb0f02-ca3b-43f8-9748-e10670610fa8`, 361 of 361 units, 840.1 s, code revision `24973d8cd69e`, manifest `7095e578e23289ac…` (hash verified, not post hoc). 3 policies (financial transfer, sensitive data/tool access, production action), 36 faults, 18 equivalent variants, 30 seeds, budgets 100/1,000/10,000, strategies random/boundary/boundary+metamorphic, ablations A1, A2, A3, A5 executed; A4 (Groq) not executed. Full tables: `benchmarks/results/REPORT.md`. Headline numbers (from that file): boundary detects 99.4–99.7% of faults at 10,000 cases in every tier versus 9.2% (T3), 46.4% (T1) and 57.5% (T2) for random; no equivalent variant diverged in 540 trials per strategy and budget (one-sided 95% upper bound 0.55% per trial); metamorphic follow-ups did not improve detection in this benchmark; witness minimization reduced mean size 14.1 → 6.7 with 36 of 36 witnesses reproducing 3 of 3.

## Research integrity notes
* These results concern 36 faults written by the tool's author and a boundary generator tuned during development against a fault probe (seed 1, 3,000 cases) before the manifest was frozen; they likely overstate boundary-strategy performance on unseen faults. No result was typed by hand; every number is computed from stored trial rows.
* Boundary-coverage and policy-feature-coverage metrics are not implemented (reported as not measured). A4 not executed. H2 (auditability) is not measured. H3 is not tested beyond the seeded faults.
* Groq code paths were never run against the live service (no key available); only the not-configured behavior and request validation are tested.
* Docker was not tested. The UI was not viewed in a real browser (none available); it was built and tested in a simulated DOM against the real backend.
* The citations in `docs/RELATED_WORK.md` were checked against primary or authoritative pages on 2026-10-02 (see that file for exceptions).

## Remaining work / known limitations
See `docs/12_LIMITATIONS.md` (specification and implementation sections).

## Phase 13 — fresh-extraction validation (evidence/phase13_*.log)
Procedure: `scripts/package.py` produced the ZIP; it was extracted into `fresh extract/AXIOM_READY` (path containing a space) on the same machine; a new virtualenv was created with `python scripts/setup.py --dev` (pip install from the pinned requirements); then:
1. `scripts/validate_fresh.py` started the server (`scripts/start.py`) on a free port with an empty temporary database and checked, through real HTTP calls, 27 conditions: backend and database initialise; UI index and asset are served; served OpenAPI equals the contract; fresh database has no experiments or findings; a real policy validates and an invalid one is rejected with a path; version created; equivalent implementations (5 adapters, 1,500 cases) run with no divergence, no relation violation and no adapter error; a seeded-fault experiment finds 77 divergent findings, only on the faulty adapters; witnesses are minimized (size 10 → 5, 1-minimal), reproduce 3 of 3; the experiment reproduces identically from its stored configuration; case, oracle trace and adapter results are retrievable; metrics are measured from stored rows; a report is generated and downloaded; overview reflects stored data; the example external adapter registers, its conformance check runs (27 of 88 vectors pass for the deliberately defective adapter, health degraded), its divergences are found and persisted; an SSRF target is rejected; Groq reports not configured and the optional endpoint answers 503 while the server stays up. Result: ALL 27 CHECKS PASSED.
2. Backend regression suite in the fresh environment: 170 passed.
3. Frontend: `npm install`, `tsc --noEmit`, production build, and 49 tests against the real backend: all passed. (A first attempt of the driver script for the frontend step failed because my shell script did not quote a path containing a space; the product code was unaffected and the step was rerun with correct quoting.)
Checks listed in the task not done as such: step 17/18 were covered by API checks above; "UI displays actual results" was verified in a simulated DOM, not in a browser.

## Phase 14 — packaging
`scripts/package.py` excludes `.env`, virtualenvs, `node_modules`, caches, databases, reports, `.git`; includes `frontend/dist`; refuses to package if a secret-like string is found. The ZIP was re-created after this Memory update (documentation and evidence files only changed since the validated extraction; all other files were verified byte-identical to the validated extraction by SHA-256).

## Phase 15 — review fixes, real-engine adapter, CLI, container, CI (2026-11-25, Windows 10 host)
Environment: Windows 10, Python 3.13.5 (project venv), Node 22.20, Docker Desktop 29.8 (Linux container, Python 3.12, OPA 1.22.4 from the official `openpolicyagent/opa:latest-static` image).

Defects found by running the suites on Windows, and fixed:
* `HttpAdapter` built a new `httpx.Client` for every request; on this host that costs ~2.5 s (TLS context), so each external evaluate took ~2.8 s and `test_register_check_and_use_correct_external_adapter` timed out. One client per adapter is reused now (closed by the pool); the per-request address re-check is unchanged. Measured: ~2,800 ms → ~3 ms per call.
* The application never closed its SQLite connection on shutdown, so the database file stayed locked on Windows. The lifespan now joins the worker and closes the database.
* Cancel race: the executor published `status='cancelled'` before finalizing metrics, so an immediate DELETE could get 409. The terminal status is now written last (as on the completed path), and delete waits up to 2 s for the worker to release a terminal experiment. Surfaced as a failure of `test_progress_cancel_and_delete` under CPU load.
* `frontend/tests/globalSetup.ts` used the system `python`; it now prefers `.venv`.
* `AXIOM_BIND=0.0.0.0` made every request fail (Host allowlist is loopback-only). Added `AXIOM_ALLOWED_HOSTS` (`test_allowed_hosts_env_extends_host_allowlist`).

Added:
* `adapters_example/opa_adapter.py`: IR → Rego translation written from IR_SPEC (no AXIOM imports), evaluated by a real OPA server; `--emit-rego`; `--translation naive` with three documented hand-written-Rego mistakes. `adapters_example/get_opa.py` downloads OPA and verifies the published SHA-256 (not executed in this session: the binary download on the host was not permitted, so live OPA tests ran in the container).
* `python -m axiom check` (`backend/axiom/cli.py`): CI gate with exit codes 0/1/2, JSON and JUnit output, witness export as replayable scenarios (`--scenarios`). Tests: `backend/tests/test_cli.py`.
* `Dockerfile` (UI built from source, OPA bundled, non-root, healthcheck), `docker-compose.yml` (loopback publish, data volume), `.dockerignore`, `.github/workflows/ci.yml` (backend on Linux + Windows with OPA, frontend build + tests, `axiom check` gate example). The workflow has not been run on GitHub yet (no remote).

Results (all from real runs):
* OPA adapter, real OPA 1.22.4 in the container: 88/88 conformance vectors; `backend/tests/test_opa_adapter.py` 12/12 passed in the container (4 live tests skip on hosts without `opa`).
* OPA vs oracle: 13 `axiom check` runs (5 policies; random, boundary, boundary+metamorphic; seeds 11 and 23; 9,000 + 15,000 cases) plus 3 × 1,500 in pytest: 0 divergences, 0 adapter errors. This is evidence about the sampled cases only.
* Naive Rego (boundary, seed 7, 1,000 cases, minimized): transfer 1 divergence (inclusive approval expiry; witness 15 → 5), deploy 9 (identical events collapsed by a set comprehension; 18 → 12), absence 93 (`not a == b`; 14 → 0), data-access 0. Every divergence was over-permissive and every witness reproduced 3/3.
* Local Windows host: backend 186 tests, 181 passed, 0 failed, 5 skipped (the 5 live OPA tests; no `opa` on the host), 206 s; frontend 49/49 and `tsc --noEmit` clean.

## Phase 16 — real-browser UI check, demo video, repository (2026-11-25)
Real-browser check with Playwright 1.65.2 + Chromium at widths of 390, 768, 1024 and 1440 px, on every page and through the full workflow (`scripts/demo_tour.py`). Defects found and fixed:
* Navigation was invisible below 1280 px: labels were hidden and the replacement element was empty, so tablet, small-laptop and phone users had no way to navigate. Medium widths now use a narrower rail with labels; phones use a scrollable tab row.
* Phone layout overflowed to 570 px because of empty absolutely-positioned spans in the nav links (removed) and a grid column without `minmax(0, 1fr)`.
* Comparison page hint always said "No differing cases in N sampled cases", even directly under a matrix showing 26 differing cases. It now gives the case count and shows the caveat only when no adapter diverges.
* The oracle trace table in the case drawer collapsed to zero height (flex shrink inside a scrolling column).
* OPA adapter: single-threaded HTTP/1.1 server; an idle keep-alive client (AXIOM's reused connection) blocked every other client until timeout. It now uses `ThreadingHTTPServer`; a second client gets its answer in 3 ms while another connection is held open.
After the fixes, the scripted tour passes with 0 console errors, 0 server errors and no overflow (140 s at demo pace).

Demo (`docs/media/axiom-demo.mp4`, 2 min 19 s, 1440×900): deploy-v1, boundary, seed 1, 1,500 cases. ref_vm 0 and opa 0 divergences; opa-naive 26 (all over-permissive), witness reproduced 3/3. OPA conformance in the UI: opa 88/88, opa-naive 83/88.

Final test status on Windows with OPA 1.22.4 installed: backend 186/186 passed, 0 skipped (225 s); frontend 49/49.
* OPA adapter lifecycle: a hard-killed adapter (pytest `kill()`, task stop) skipped its cleanup and left the opa server running; 10 orphaned servers had built up. The opa child now lives in a Windows Job Object with kill-on-close (`PR_SET_PDEATHSIG` on Linux, a SIGTERM handler elsewhere). Regression test: `test_opa_child_does_not_outlive_a_killed_adapter`.
* OPA adapter startup race: opa's port was taken from the free ports before the adapter bound its own, so opa could take the adapter's port (one unexplained local failure in about 10 runs fits this). The adapter now binds first. Afterwards: 13/13 OPA tests in each of 2 full runs, with 0 opa processes left behind.
* GitHub Actions, first run on push: all 4 jobs passed (backend on ubuntu-latest and windows-latest with OPA, frontend build and tests, `axiom check` gate).
