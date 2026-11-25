# AXIOM

Authorization eXpression & Interoperability Oracle for Agent Policies.

AXIOM compares the decisions of authorization-policy implementations against an independent reference. You define a policy in a small canonical form, run it through several implementations (built-in, seeded-fault variants, or your own system through the Adapter Protocol), and review every case where an implementation's ALLOW/DENY differs from the oracle. Each divergence can be reduced to a small witness that still shows the difference and can be reproduced.

AXIOM identifies behavioral differences between the canonical specification and tested implementations. It does not prove an implementation correct, and a run with no differing cases says nothing beyond the cases sampled.

**Core AXIOM requires no API key or external service.** Groq is optional (policy drafting, scenario suggestions, explanations) and never decides ALLOW/DENY; see `API_KEYS.md`.

## Install and run

Requirements: Python 3.11 or newer. The UI is pre-built in `frontend/dist`; Node is only needed to rebuild it.

```
# Windows PowerShell                          # macOS / Linux
python scripts/setup.py                        python3 scripts/setup.py
.\.venv\Scripts\python scripts/start.py --open ./.venv/bin/python scripts/start.py --open
```

`scripts/setup.ps1`, `scripts/start.ps1`, `scripts/setup.sh` and `scripts/start.sh` wrap the same commands. Setup needs network access once (pip); running AXIOM does not. AXIOM serves the API and UI on `http://127.0.0.1:8000`; data is stored in `data/axiom.db` (override with `AXIOM_DB_PATH`).

First steps in the UI: Policies → New policy → Save as new version → Experiments → New experiment → choose `ref_vm`, `ref_sql` and a seeded-fault adapter such as `fault.transfer.T1.04` (for a transfer policy, see `examples/policies/transfer-v1.json`) → Create and run → Results → Witnesses.

## What is in the repository

| Path | Content |
|---|---|
| `backend/axiom/` | IR validation, oracle, implementations A (bytecode VM) and B (SQL), adapters, generators, metamorphic relations, minimizer, fault library, differential engine, benchmark, API |
| `frontend/` | React + TypeScript UI (`src/`), real-backend tests (`tests/`), pre-built `dist/` |
| `contracts/openapi.yaml` | The API contract; the server registers its routes from it |
| `docs/` | Specification and design documents; start with `docs/IR_SPEC.md`, `docs/ADAPTER_PROTOCOL.md`, `docs/FRONTEND_BACKEND_ALIGNMENT.md`, `docs/08_BENCHMARK_SPECIFICATION.md` |
| `schemas/`, `examples/`, `conformance/` | IR schema, three benchmark policies plus two probes, 88 conformance vectors |
| `adapters_example/` | A working external adapter (HTTP and stdio) |
| `benchmarks/` | Frozen manifest and hash, small-domain definitions, results of the benchmark run |
| `evidence/` | Logs of the test runs and validation described in `Memory.md` |
| `Memory.md` | Phase-by-phase build record, decisions, results and limitations |

## Tests

```
python scripts/setup.py --dev
cd backend && ../.venv/bin/python -m pytest          # Windows: ..\.venv\Scripts\python -m pytest
cd ../frontend && npm install && npm test            # starts the real backend; needs Node 20+
```

## Run the benchmark

From the UI (Results → Benchmarks → Run benchmark) or `python scripts/run_benchmark.py`. The manifest (`benchmarks/MANIFEST.json`) is frozen and hashed; a mismatch blocks the run unless it is marked post hoc. Results in `benchmarks/results/` were produced by this command; see `Memory.md` for the exact environment and the limitations that apply.

## Connect your own authorization system

Implement the Adapter Protocol (`docs/ADAPTER_PROTOCOL.md`, example in `adapters_example/`), register it under Adapters, run Test connection, and select it in an experiment. Only point AXIOM at test or staging instances.
