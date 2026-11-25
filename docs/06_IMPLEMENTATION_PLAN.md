# AXIOM Implementation Plan (NORMATIVE gates)

Dependency order; no phase may be skipped. Each phase ends with implementation, focused tests, integration checks, a `Memory.md` update listing the exact commands run and result summaries, evidence files under `evidence/phase_N/`, and all exit criteria below passing **in a fresh shell**. If something cannot be run, write `NOT RUN: <reason>`; never write "passed".

| Phase | Name | Exit criteria |
|---|---|---|
| 0 | Requirements and Architecture | this specification read; inconsistencies recorded in `Memory.md`; repository layout from `02_TRD.md` created; `Memory.md` baseline |
| 1 | Repository / Foundation | backend and frontend skeletons; lock files; lint and type-check config; migration runner creates the DB; `GET /health` works; one passing test on each side |
| 2 | Canonical Policy IR | schema loads; four example policies and the three benchmark policies validate; the static checker rejects at least 15 crafted invalid policies (type errors, undeclared refs, `event.*` outside scope, limit violations); canonical serializer matches golden checksums; round-trip stable |
| 3 | Independent Oracle | passes all 88 vectors in `conformance/`; totality property test; import-graph test clean; trace format per `IR_SPEC.md` §12 |
| 4 | Independent Policy Implementations | implementations A and B each pass all 88 vectors without reading the oracle source; import-graph and mutation-visibility tests; exhaustive tri-agreement on small domains; 10,000-case randomized tri-agreement per policy with zero disagreement (seeds recorded) |
| 5 | Differential Engine | outcome classification including `ERROR`; timeouts; reproducibility; a deliberately divergent adapter produces the expected findings; an equivalent variant produces none |
| 6 | Boundary / Property / Metamorphic Generation | generators emit only valid states; boundary targets enumerated from the IR; each relation has an applicable test and a correctly-skipped test; oracle satisfies every applicable relation over ≥ 10,000 cases |
| 7 | Witness Minimization + Fault Library | property tests from `MINIMIZER_SPEC.md` §7; ≥ 36 detectable faults admitted over the three benchmark policies; equivalent variants verified; `benchmarks/MANIFEST.json` and hash written before any benchmark run |
| 8 | Database + API | every operation in `contracts/openapi.yaml` implemented and tested incl. error shapes, limits, pagination, filters, sorting; the running app's OpenAPI equals `contracts/openapi.yaml`; Host/Origin checks; restart recovery (`running` → `failed`); missing-Groq-key behavior |
| 9 | Frontend | nine pages with the states in `FRONTEND_BACKEND_ALIGNMENT.md`; typed client generated from OpenAPI; component tests; E2E tests against the real backend (no mocks); keyboard-only golden path; contrast script; test greps the built bundle for banned phrases (`UI_COPY.md`) and placeholder numbers |
| 10 | External Adapter SDK / Integration | adapter authoring guide and example server in a non-Python language or a minimal second-process Python example; HTTP and process adapters pass `checkAdapter`; SSRF tests (link-local, rebinding simulation, redirects); invalid adapter responses handled as `ERROR`, never as `DENY`; results persisted with snapshot |
| 11 | Security + Full Testing | each threat in `11_SECURITY.md` mapped to an executed test; dependency audits saved or `NOT RUN`; full suite green; the 12 verifications in `08_BENCHMARK_SPECIFICATION.md` §6 executed |
| 12 | Research Benchmark + Ablations | frozen suite run (30 seeds × budgets); outputs only from stored rows; report with the five sections of `07_RESEARCH_METHODOLOGY.md`; no tuning after observing results |
| 13 | Final Validation | fresh extract into a path containing a space; install (offline from wheelhouse); golden path in the UI; equivalent run (no divergence), seeded-fault run (divergence), minimize, reproduce, external adapter run, run with no Groq key |
| 14 | Packaging | `AXIOM_READY.zip` only; no `.env`, caches, `node_modules`, virtualenvs; checksum file; quick start for PowerShell and POSIX |
