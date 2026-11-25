# AXIOM

Authorization eXpression & Interoperability Oracle for Agent Policies.

AXIOM compares the decisions of authorization-policy implementations against an independent reference. You define a policy in a small canonical form, run it through several implementations (built-in, seeded-fault variants, or your own system through the Adapter Protocol), and review every case where an implementation's ALLOW/DENY differs from the oracle. Each divergence can be reduced to a small witness that still shows the difference and can be reproduced.

AXIOM identifies behavioral differences between the canonical specification and tested implementations. It does not prove an implementation correct, and a run with no differing cases says nothing beyond the cases sampled.

## Demo

[![AXIOM demo: real Open Policy Agent versus a naive Rego translation](docs/media/results-cases.png)](docs/media/axiom-demo.mp4)

**[Watch the 2-minute demo (MP4)](docs/media/axiom-demo.mp4).** A deploy policy is evaluated by the oracle, AXIOM's reference VM, a real OPA server, and the same policy hand-translated to Rego with three common mistakes. Over 1,500 boundary cases, OPA agrees with the oracle on every case. The naive Rego allows 26 requests that the policy denies, and AXIOM minimizes each one into a witness that reproduces 3 of 3 times.

| Policy workspace | Witness explorer | Agreement matrix |
|---|---|---|
| ![policy](docs/media/policy.png) | ![witness](docs/media/witness.png) | ![comparison](docs/media/comparison.png) |

The video and screenshots are produced by `scripts/demo_tour.py`, which drives the whole workflow in a real Chromium browser through Playwright and fails on console errors, server errors or horizontal overflow.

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
| `adapters_example/` | External adapters (HTTP and stdio): a protocol example and the Open Policy Agent / Rego adapter |
| `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Container image (with OPA) and CI pipeline |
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

## Run in Docker

```
docker compose up --build          # then open http://localhost:8000 ; data persists in the axiom-data volume
```

The image builds the UI from source, bundles the Open Policy Agent binary for the OPA adapter, runs as a non-root user and binds to loopback on the host. AXIOM has no user authentication; to reach it from another machine on a trusted network, publish the port more widely and list the host name in `AXIOM_ALLOWED_HOSTS` (see `docs/RUNTIME_AND_LIMITS.md`).

## Use it in CI: `axiom check`

```
cd backend
python -m axiom check --policy ../examples/policies/transfer-v1.json \
    --adapter ref_vm --http-adapter opa=http://127.0.0.1:9200 \
    --cases 2000 --minimize --junit axiom.xml --export-witnesses witnesses/
```

Runs one experiment in-process (temporary database unless `--db`), prints per-adapter divergence counts and minimized witnesses, and exits `0` (no divergence in the sampled cases), `1` (divergence; with `--fail-on any` also adapter errors) or `2` (invalid input or setup). `--junit` and `--json` write reports, and `--export-witnesses` saves each minimized witness as a scenario file. Pass those files back with `--scenarios` to keep them as permanent regression cases. `.github/workflows/ci.yml` runs the test suites on Linux and Windows and shows the gate.

## Test a real policy engine: Open Policy Agent

`adapters_example/opa_adapter.py` translates the IR into Rego (written from `docs/IR_SPEC.md` only, with no AXIOM imports) and lets a real OPA server make every decision:

```
python adapters_example/get_opa.py                                   # once: downloads opa and verifies its SHA-256
python adapters_example/opa_adapter.py --transport http --port 9200   # register http://127.0.0.1:9200 under Adapters
python adapters_example/opa_adapter.py --emit-rego examples/policies/transfer-v1.json    # inspect the generated Rego
```

`--translation naive` reproduces three common hand-written Rego mistakes (set instead of array comprehension in aggregates, `not a == b` for `!=`, inclusive approval expiry). OPA evaluates the policy correctly as written, and AXIOM finds and minimizes the resulting divergences. `backend/tests/test_opa_adapter.py` runs these checks whenever `opa` is installed.

## Connect your own authorization system

Implement the Adapter Protocol (`docs/ADAPTER_PROTOCOL.md`, example in `adapters_example/`), register it under Adapters, run Test connection, and select it in an experiment. Only point AXIOM at test or staging instances.
