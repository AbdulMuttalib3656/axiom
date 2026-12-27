# AXIOM

**Differential testing for authorization policies.** AXIOM finds the cases where an authorization implementation (Open Policy Agent, a gateway rule, your own service code) decides ALLOW/DENY differently from the written policy, and shrinks each one to a small, reproducible witness.

[![ci](https://github.com/AbdulMuttalib3656/axiom/actions/workflows/ci.yml/badge.svg)](https://github.com/AbdulMuttalib3656/axiom/actions/workflows/ci.yml)
[![live demo](https://img.shields.io/badge/live%20demo-Render-0b6b63)](https://axiom-vhk5.onrender.com/)
![python](https://img.shields.io/badge/python-3.11%2B-3776ab) ![react](https://img.shields.io/badge/react-18-61dafb) ![opa](https://img.shields.io/badge/Open%20Policy%20Agent-1.22-7d9199) ![tests](https://img.shields.io/badge/tests-242%20passing-2ea44f) ![license](https://img.shields.io/badge/license-MIT-blue)

Authorization rules are written once and implemented several times. Bugs hide at the boundaries: `<=` versus `<`, an approval accepted at its exact expiry second, a rolling window that includes the edge event, two identical events counted once. Example-based tests rarely probe these systematically. AXIOM generates boundary-directed cases from the policy itself, runs every implementation against an independent reference oracle, and reports each disagreement with its direction (*over-permissive* or *over-restrictive*).

## Demo

**[Try the live demo](https://axiom-vhk5.onrender.com/)** *(hosted on Render's free tier — first load may take ~50–90 s to wake up, and saved runs reset on restart).*

[![AXIOM run summary: real Open Policy Agent agrees with the policy, a hand-written Rego version allows 26 requests it should deny](docs/media/run.png)](docs/media/axiom-demo.mp4)

**[Watch the demo (MP4, 1 min 43 s)](docs/media/axiom-demo.mp4).** A production-deploy policy is run against the oracle, AXIOM's reference VM, a real OPA server, and the same policy hand-written in Rego with three common mistakes. Over 1,500 boundary cases, OPA agrees with the oracle on every case. The naive Rego **allows 26 deploys the policy forbids**, and each one is minimized into a witness that reproduces 3 of 3 times.

**New here?** Open the app and press **Run the sample check** on the start page. It runs a funds-transfer policy against two correct implementations and one buggy copy in a few seconds, then walks you from the summary to the smallest failing input.

| Start page | Witness explorer | Agreement matrix |
|---|---|---|
| ![start page](docs/media/overview.png) | ![witness](docs/media/witness.png) | ![comparison](docs/media/comparison.png) |
| **Policy workspace** | **Every case, filtered to disagreements** | **On a phone** |
| ![policy](docs/media/policy.png) | ![results](docs/media/results-cases.png) | ![mobile](docs/media/overview-mobile.png) |

## Results

All figures come from stored runs: the frozen benchmark (`benchmarks/results/REPORT.md`; 361 units, 36 seeded faults, 18 equivalent variants, 30 seeds) and the OPA runs described below.

**Detection rate of seeded faults at 10,000 cases**

| Fault tier | Random testing | AXIOM boundary generation |
|---|---|---|
| T1 (simple) | 46.4% | **99.7%** |
| T2 (moderate) | 57.5% | **99.7%** |
| T3 (subtle: windows, ordering, binding) | 9.2% | **99.4%** |

**Median cases until the first divergence**

| Fault tier | Random | Boundary | Speed-up |
|---|---|---|---|
| T1 | 91 | 29 | 3.1× |
| T2 | 576 | 104 | 5.5× |
| T3 | 3,705 | 202 | **18×** |

| Metric | Result |
|---|---|
| False divergences on equivalent implementations | **0 of 4,860 trials** (one-sided 95% upper bound 0.55% per trial) |
| Witness size after minimization | **14.1 → 6.7** on average (52% smaller), mean 18 ms; 36/36 reproduce 3 of 3; 36/36 are 1-minimal |
| Real OPA 1.22.4 conformance | **88 / 88** vectors |
| Real OPA vs oracle | **0 disagreements in ~28,500 cases** (5 policies; random, boundary and metamorphic strategies) |
| Hand-written Rego with common mistakes | caught in **3 of 3** bug classes, all over-permissive (table below) |
| External adapter call latency | ~2,800 ms → **~3 ms** after reusing the HTTP client (Windows) |
| Test suite | **242 tests** (190 backend, 52 frontend), CI on Linux and Windows |

Naive Rego translation (`opa_adapter.py --translation naive`, boundary strategy, seed 7, 1,000 cases):

| Policy | Mistake | Divergences | Effect |
|---|---|---|---|
| deploy | identical events collapsed by a *set* comprehension, so the rate limit is bypassed | 9 | over-permissive |
| transfer | approval accepted at its exact expiry second (inclusive end) | 1 | over-permissive |
| absence | `not a == b` used for `!=`, true when the field is missing | 93 | over-permissive |
| data-access | none of the three mistakes is reachable | 0 | none |

> These are results about the sampled cases and the listed faults. The seeded faults and the generator share an author, and the generator was tuned before the benchmark manifest was frozen, so the boundary figures are likely optimistic for unseen faults. A run with no divergence is not a proof of correctness. See [limitations](docs/12_LIMITATIONS.md).

## Architecture

```mermaid
flowchart LR
  P["Policy<br/>(canonical IR, checksummed)"] --> G["Case generator<br/>boundary / random / metamorphic"]
  G --> X["Differential executor"]
  X --> O["Independent oracle<br/>(reference decision + trace)"]
  X --> I["Implementations<br/>ref_vm · ref_sql · faults · OPA · your system"]
  O --> D{"Same<br/>decision?"}
  I --> D
  D -- no --> M["Minimizer<br/>1-minimal witness, re-run 3×"]
  D --> S[("SQLite")]
  M --> S
  S --> U["UI · REST API · reports · axiom check"]
```

1. **Policy IR.** A policy is a small, typed JSON document (limits, rolling windows, approvals, event ordering, resource binding) with exact semantics in [IR_SPEC.md](docs/IR_SPEC.md). It is validated, canonicalized and checksummed.
2. **Generation.** Boundary targets are derived from the policy itself (limit −2…+2, window edges, approval validity edges, ordering and binding mismatches), mixed with random cases and metamorphic follow-ups (MR1–MR8). Every case is reproducible from its seed.
3. **Differential execution.** The oracle, a tree interpreter written only from the spec, decides first. Each implementation is then called through one adapter interface. Built-in implementations are a bytecode VM and a SQL engine that share no code with the oracle; external ones speak a JSON protocol over HTTP or stdio.
4. **Minimization.** Each divergence is reduced with delta debugging and domain-specific passes until removing anything makes the difference disappear. It is then re-executed 3 times.
5. **Review.** Results, case traces, witnesses, an agreement matrix and exportable reports appear in the UI, through 47 REST endpoints, and via `axiom check` in CI.

Details, a sequence diagram, the data model and the deployment view are in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

## Quick start

Requirements: Python 3.11+ (the UI is pre-built; Node 20+ only to rebuild it).

```bash
python scripts/setup.py                          # creates .venv and installs pinned dependencies
.venv/bin/python scripts/start.py --open         # Windows: .venv\Scripts\python scripts\start.py --open
```

Open http://127.0.0.1:8000. Then go to Policies → New policy → paste `examples/policies/transfer-v1.json` → Save. Next, Experiments → New experiment → select `ref_vm` and a seeded fault such as `fault.transfer.T1.04` → Create and run. Finally, open Results and Witnesses.

Or with Docker (includes OPA):

```bash
docker compose up --build                        # http://localhost:8000, data in the axiom-data volume
```

## Deployment

AXIOM ships as a container image: multi-stage build, non-root user, healthcheck, persistent `/data` volume, OPA bundled. It **fails closed**: it refuses to listen on a public interface unless authentication is configured.

```bash
docker build -t axiom .
docker run -d --name axiom -p 8000:8000 -v axiom-data:/data \
  -e AXIOM_AUTH='admin:a-long-password' \
  -e AXIOM_ALLOWED_HOSTS='axiom.example.com' \
  axiom
```

Put it behind a TLS-terminating reverse proxy (Caddy, nginx, a cloud load balancer) and set `AXIOM_FORWARDED_ALLOW_IPS` to the proxy's address. Tagging a release (`git tag v1.1.0 && git push origin v1.1.0`) runs `release.yml`, which smoke-tests the image (health, 401 without credentials, 200 with credentials, OPA present) and publishes it to `ghcr.io/<owner>/axiom`.

| Variable | Purpose | Default |
|---|---|---|
| `AXIOM_AUTH` | HTTP Basic credentials `user:password` (≥ 8-character password) for the UI and API; `/api/v1/health` stays open for probes | off |
| `AXIOM_ALLOWED_HOSTS` | public host names accepted in the `Host` header (DNS-rebinding defence) | loopback only |
| `AXIOM_BIND`, `AXIOM_PORT` | listen address and port | `127.0.0.1`, `8000` (`0.0.0.0` in the image) |
| `AXIOM_FORWARDED_ALLOW_IPS` | proxies trusted for `X-Forwarded-*` | `127.0.0.1` |
| `AXIOM_DB_PATH`, `AXIOM_REPORTS_DIR` | storage | `data/` (`/data` in the image) |
| `AXIOM_ADAPTER_ALLOWED_HOSTS` | extra hosts HTTP adapters may call (SSRF allowlist) | loopback only |
| `AXIOM_ALLOW_UNAUTHENTICATED` | explicit opt-out of the auth requirement, for loopback-only port mappings | unset |
| `GROQ_API_KEY` | optional policy drafting and explanations; never used for decisions | unset |

Every response carries CSP, `X-Frame-Options: DENY`, `nosniff` and `Referrer-Policy` headers. Writes require a same-origin request. AXIOM is a single-process service for one team (one worker, one SQLite file), not a multi-tenant SaaS. Full security model: [docs/11_SECURITY.md](docs/11_SECURITY.md).

## Use it in CI: `axiom check`

```bash
cd backend
python -m axiom check --policy ../examples/policies/transfer-v1.json \
    --adapter ref_vm --http-adapter opa=http://127.0.0.1:9200 \
    --cases 2000 --minimize --junit axiom.xml --export-witnesses witnesses/
```

Exit code `0` means no divergence in the sampled cases, `1` means divergence (with `--fail-on any`, adapter errors also count), and `2` means invalid input. `--junit` and `--json` write reports. `--export-witnesses` saves each minimized witness as a scenario file; replay them with `--scenarios` to keep them as permanent regression tests. See the `axiom-check` job in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Test a real policy engine: Open Policy Agent

[`adapters_example/opa_adapter.py`](adapters_example/opa_adapter.py) translates the IR into Rego (from the spec only, with no AXIOM imports) and lets a real OPA server make every decision. AXIOM's absence semantics map onto Rego's *undefined*, aggregates use array comprehensions, and the OPA process is tied to the adapter's lifetime (a Windows Job Object, or `PR_SET_PDEATHSIG` on Linux).

```bash
python adapters_example/get_opa.py                                   # downloads opa, verifies its SHA-256
python adapters_example/opa_adapter.py --port 9200                   # register http://127.0.0.1:9200 under Adapters
python adapters_example/opa_adapter.py --emit-rego examples/policies/transfer-v1.json    # inspect the generated Rego
python adapters_example/opa_adapter.py --port 9201 --translation naive                   # the buggy hand-written variant
```

## Connect your own authorization system

Implement three JSON messages (`manifest`, optional `load`, `evaluate`) over HTTP or stdio. The spec is in [docs/ADAPTER_PROTOCOL.md](docs/ADAPTER_PROTOCOL.md), with a walkthrough in [docs/ADAPTER_AUTHORING_GUIDE.md](docs/ADAPTER_AUTHORING_GUIDE.md) and a template in [`adapters_example/example_adapter.py`](adapters_example/example_adapter.py). Register the adapter under Adapters, run *Test connection* (all 88 conformance vectors), and select it in an experiment. Point AXIOM only at test or staging instances.

## Testing

```bash
python scripts/setup.py --dev
cd backend && ../.venv/bin/python -m pytest          # 190 tests; the live OPA tests run when opa is installed
cd ../frontend && npm ci && npm test                 # 52 tests against the real backend (no mocks)
python scripts/validate_fresh.py                     # 27 end-to-end checks through the HTTP API of a fresh server
python scripts/demo_tour.py --reset                  # optional: real-browser tour (needs Playwright + Chromium)
```

The suites cover the IR validator (21 invalid-policy cases, limits, policy-bomb defence), the 88 conformance vectors on every implementation, tri-agreement on exhaustive small domains, Hypothesis property tests, the import-graph independence gate, adapter misbehaviour (malformed, slow, crashing, oversized, SSRF, DNS rebinding), the API contract (every response validated against the OpenAPI schema), security (auth, headers, Host and Origin checks), the CLI, and live OPA. CI runs the backend on Ubuntu and Windows with OPA, builds and tests the UI, and exercises the `axiom check` gate.

## Reproduce the benchmark

```bash
python scripts/run_benchmark.py              # or UI: Results → Benchmarks → Run benchmark
python scripts/export_benchmark_report.py    # rewrites benchmarks/results/REPORT.md from stored rows
```

The manifest (`benchmarks/MANIFEST.json`) is frozen and hash-checked. A mismatch blocks the run unless it is marked post hoc. The original run took 840 s on one CPU.

## Repository layout

| Path | Content |
|---|---|
| `backend/axiom/` | IR, oracle, implementations (VM, SQL), adapters, generators, minimizer, faults, executor, benchmark, API, CLI, server |
| `backend/tests/` | backend test suite |
| `frontend/` | React + TypeScript UI (`src/`), real-backend tests (`tests/`), pre-built `dist/` |
| `adapters_example/` | OPA/Rego adapter, OPA downloader, protocol example adapter |
| `contracts/openapi.yaml` | API contract; the server registers its routes from it and the UI client is generated from it |
| `schemas/`, `examples/`, `conformance/` | JSON schemas, example policies, 88 conformance vectors |
| `benchmarks/` | frozen manifest and hash, small domains, results |
| `docs/` | architecture and specifications (index below), demo media |
| `scripts/` | setup/start, benchmark, client generator, fresh-install validation, browser tour |
| `Dockerfile`, `docker-compose.yml`, `.github/workflows/` | container image, CI, release |

## Documentation

| Document | Topic |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | components, experiment sequence, data model, deployment |
| [IR_SPEC.md](docs/IR_SPEC.md) | policy language and exact decision semantics (normative) |
| [ADAPTER_PROTOCOL.md](docs/ADAPTER_PROTOCOL.md) · [ADAPTER_AUTHORING_GUIDE.md](docs/ADAPTER_AUTHORING_GUIDE.md) | connecting implementations |
| [EXPERIMENT_PROTOCOL.md](docs/EXPERIMENT_PROTOCOL.md) · [METAMORPHIC_RELATIONS.md](docs/METAMORPHIC_RELATIONS.md) · [MINIMIZER_SPEC.md](docs/MINIMIZER_SPEC.md) | generation, relations, minimization |
| [INDEPENDENCE.md](docs/INDEPENDENCE.md) | how the oracle and implementations are kept independent |
| [08_BENCHMARK_SPECIFICATION.md](docs/08_BENCHMARK_SPECIFICATION.md) · [07_RESEARCH_METHODOLOGY.md](docs/07_RESEARCH_METHODOLOGY.md) | benchmark design and hypotheses |
| [09_API_CONTRACT.md](docs/09_API_CONTRACT.md) · [05_BACKEND_SCHEMA.md](docs/05_BACKEND_SCHEMA.md) · [FRONTEND_BACKEND_ALIGNMENT.md](docs/FRONTEND_BACKEND_ALIGNMENT.md) | API, database, UI-to-endpoint map |
| [11_SECURITY.md](docs/11_SECURITY.md) · [RUNTIME_AND_LIMITS.md](docs/RUNTIME_AND_LIMITS.md) · [12_LIMITATIONS.md](docs/12_LIMITATIONS.md) | security model, configuration and limits, limitations |
| [RELATED_WORK.md](docs/RELATED_WORK.md) | prior work this builds on |

## Tech stack

Python 3.11+ · FastAPI · Uvicorn · SQLite (WAL) · jsonschema · httpx · Hypothesis and pytest · React 18 · TypeScript 5 · Vite · TanStack Query · Vitest · Playwright · Open Policy Agent · Docker · GitHub Actions.

## License

[MIT](LICENSE) © 2026 Abdul Muttalib
