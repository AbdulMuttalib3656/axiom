# AXIOM — Technical Requirements

## Stack
Backend: Python ≥ 3.11, FastAPI, SQLite through the standard-library `sqlite3` module, `jsonschema`, PyYAML (`safe_load` only), `httpx` for HTTP adapters; Hypothesis in tests. Requests are validated against the schemas in `contracts/openapi.yaml` and routes are registered from that file, so the served API equals the contract. Frontend: React 18, TypeScript 5, Vite, React Router, TanStack Query, plain CSS with design tokens, Vitest and Testing Library. Pins, packaging, execution model and numeric limits: `RUNTIME_AND_LIMITS.md`.

## Modules (suggested layout)
```
backend/axiom/
  ir/            models.py, validate.py, canonical.py            (data classes, static checks, checksum)
  oracle/        interpreter.py, trace.py                         (independent path 1)
  adapters/      base.py, registry.py, protocol.py, http.py, process.py
    ref_vm/      compiler.py, vm.py                               (independent path 2)
    ref_sql/     compiler.py, runner.py                           (independent path 3)
  transforms/    semantics-preserving rewrites (equivalent variants)
  faults/        fault injection for seeded-fault adapters
  generate/      boundary.py, random.py, metamorphic.py, valid.py
  engine/        executor.py, classify.py, worker.py
  minimize/      ddmin.py, passes.py
  benchmark/     manifest.py, runner.py, stats.py
  api/           routers per tag, errors.py, security.py (Host/Origin)
  db/            models.py, migrations/
  ai/            groq_client.py (optional)
frontend/src/    pages/, components/, api/ (typed client generated from contracts/openapi.yaml), styles/
```

## Interfaces
* Adapter interface: `evaluate(policy | checksum, state, action) -> ALLOW | DENY | ERROR(kind)`; wire form in `ADAPTER_PROTOCOL.md`.
* Policy semantics: `IR_SPEC.md`. Oracle trace format: `IR_SPEC.md` §12.
* API: `contracts/openapi.yaml`; the frontend uses a client generated from it, so a UI call to a non-existent endpoint fails at compile time.

## Determinism
Same IR checksum + experiment seed + code revision + manifest checksum ⇒ identical generated cases and identical oracle outcomes. Hypothesis runs with explicit seeds; no wall clock in evaluation (`state.now` is data).

## Error model, logging
Errors follow `09_API_CONTRACT.md`. Structured JSON logs with request ids; policy values, adapter metadata and tokens are never logged; a redaction test covers `Authorization` headers and environment-variable values.

## Testing requirements
Unit, property, integration (API with real SQLite), conformance (88 vectors on each path), end-to-end (UI against the real backend), security (SSRF, limits, hostile input), packaging (fresh extract). The twelve scenarios in `08_BENCHMARK_SPECIFICATION.md` §6 must each map to at least one executed test, not documentation.
