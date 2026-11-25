# AXIOM Architecture

AXIOM is a single Python process: a FastAPI backend (REST API, background worker, SQLite) that also serves the pre-built React UI. The core needs no external service. External policy engines (such as Open Policy Agent) are connected through a small JSON adapter protocol.

## 1. Components

```mermaid
flowchart LR
  subgraph Clients
    UI["React UI<br/>(frontend/dist)"]
    CLI["axiom check<br/>(CI gate)"]
  end
  subgraph AXIOM["AXIOM process (FastAPI + worker)"]
    API["REST API<br/>47 operations, routes registered<br/>from contracts/openapi.yaml"]
    W["Worker<br/>one job at a time"]
    GEN["Case generator<br/>boundary, random,<br/>metamorphic MR1-MR8"]
    OR["Oracle<br/>tree interpreter of IR_SPEC"]
    EX["Differential executor"]
    MIN["Witness minimizer<br/>ddmin + domain passes"]
    DB[("SQLite<br/>13 tables")]
  end
  subgraph Impl["Implementations behind one adapter interface"]
    VM["ref_vm<br/>bytecode VM"]
    SQL["ref_sql<br/>SQL on SQLite"]
    F["36 seeded faults,<br/>6 equivalent variants"]
    OPA["OPA adapter<br/>IR to Rego, real OPA server"]
    EXT["Your system<br/>(HTTP or stdio adapter)"]
  end
  UI --> API
  CLI --> API
  API --> W --> EX
  GEN --> EX
  EX --> OR
  EX --> VM & SQL & F
  EX -- "axiom-adapter/1 JSON" --> OPA & EXT
  EX --> MIN --> DB
  EX --> DB
  API --> DB
```

| Component | Code | Responsibility | Specification |
|---|---|---|---|
| IR layer | `backend/axiom/ir/` | JSON-schema and semantic validation, canonical JSON, SHA-256 checksum | `IR_SPEC.md` |
| Oracle | `backend/axiom/oracle/` | deterministic reference decision with rule-by-rule trace | `IR_SPEC.md`, `INDEPENDENCE.md` |
| Adapters | `backend/axiom/adapters/` | uniform `evaluate` for built-in, process and HTTP implementations; SSRF and process-safety checks | `ADAPTER_PROTOCOL.md` |
| Generators | `backend/axiom/generate/` | boundary targets derived from the policy (limits, windows, approvals, ordering, binding), random cases, metamorphic follow-ups | `METAMORPHIC_RELATIONS.md`, `EXPERIMENT_PROTOCOL.md` |
| Executor and worker | `backend/axiom/engine/` | runs cases, classifies outcomes, enforces budgets and timeouts, cancellation, restart recovery | `RUNTIME_AND_LIMITS.md` |
| Minimizer | `backend/axiom/minimize/` | shrinks a divergent case to a 1-minimal witness and re-runs it 3 times | `MINIMIZER_SPEC.md` |
| Faults and benchmark | `backend/axiom/faults/`, `backend/axiom/benchmark/` | seeded faults, frozen hash-checked manifest, trials, bootstrap statistics | `08_BENCHMARK_SPECIFICATION.md` |
| Persistence | `backend/axiom/db/` | SQLite with numbered migrations, WAL mode | `05_BACKEND_SCHEMA.md` |
| API | `backend/axiom/api/` | REST endpoints, request validation from the contract, reports, security middleware | `09_API_CONTRACT.md`, `contracts/openapi.yaml` |
| CLI | `backend/axiom/cli.py` | `axiom check` for CI: exit codes, JUnit/JSON, witness export and replay | README |
| UI | `frontend/src/` | nine pages on a client generated from the contract | `FRONTEND_BACKEND_ALIGNMENT.md` |
| OPA adapter | `adapters_example/opa_adapter.py` | IR to Rego translation, OPA server lifecycle | module docstring |

## 2. One experiment, end to end

```mermaid
sequenceDiagram
  participant U as UI / CLI
  participant A as API
  participant W as Worker
  participant G as Generator
  participant O as Oracle
  participant I as Implementations
  participant M as Minimizer
  participant D as SQLite
  U->>A: POST /experiments (policy version, adapters, strategy, seed, budget)
  A->>D: store config + checksum
  U->>A: POST /experiments/{id}/run
  A->>W: enqueue
  loop each case (seeded, reproducible)
    W->>G: next case
    W->>O: evaluate (ALLOW / DENY + trace)
    W->>I: evaluate on each adapter (timeout per call)
    W->>D: case, results, findings (direction: over-permissive / over-restrictive)
  end
  W->>M: minimize each semantic divergence
  M->>I: re-evaluate candidates
  M->>D: witness (size before/after, reproduced 3/3)
  U->>A: GET results, witnesses, comparison, report
```

## 3. Rules that keep the comparison meaningful

1. The oracle and each built-in implementation are separate code paths that share only IR data and the canonical serializer. An import-graph test enforces this (`INDEPENDENCE.md`).
2. `ref_vm` and `ref_sql` do not import each other or any shared evaluation helper. Both pass all 88 conformance vectors independently.
3. External adapters receive the canonical IR plus a state and action, and return `ALLOW`, `DENY` or `ERROR`. `ERROR` is never treated as `DENY`.
4. Every experiment is reproducible from its stored configuration, seed and code revision (a SHA-256 of the backend source).
5. Groq is optional and never takes part in a decision, an equivalence judgement, or a benchmark number.

## 4. Data model

```mermaid
erDiagram
  policies ||--o{ policy_versions : has
  policy_versions ||--o{ experiments : "tested by"
  experiments ||--o{ experiment_adapters : uses
  adapters ||--o{ experiment_adapters : "selected in"
  experiments ||--o{ experiment_cases : generates
  experiment_cases ||--o{ adapter_results : "one per adapter"
  experiment_cases ||--o{ findings : produces
  findings ||--o{ witnesses : "minimized into"
  experiments ||--o{ experiment_metrics : summarizes
  experiments ||--o{ reports : exports
  benchmark_suites ||--o{ benchmark_trials : runs
```

Policy versions are immutable and identified by checksum. Deleting an experiment cascades to its cases, results, findings, witnesses, metrics and reports. Full column definitions are in `05_BACKEND_SCHEMA.md`.

## 5. Deployment

```mermaid
flowchart LR
  B["Browser / CI job"] -- HTTPS --> P["Reverse proxy<br/>(TLS termination)"]
  P -- "HTTP + Basic auth" --> C["axiom container<br/>python -m axiom serve<br/>non-root, healthcheck"]
  C --> V[("/data volume<br/>axiom.db, reports")]
  C -. "loopback" .-> O["opa server<br/>(bundled, started by the OPA adapter)"]
```

* **Image:** multi-stage `Dockerfile` (UI built from source, static OPA binary, Python 3.12 slim, non-root user, `/api/v1/health` healthcheck). `release.yml` publishes it to GHCR on version tags after a smoke test.
* **Fail-closed startup** (`backend/axiom/server.py`): AXIOM refuses to listen on a non-loopback address unless `AXIOM_AUTH` is set (or the operator explicitly sets `AXIOM_ALLOW_UNAUTHENTICATED=1` for a loopback-only port mapping). Weak passwords (< 8 characters) are rejected.
* **Request guard** (`backend/axiom/api/app.py`): Host allowlist (DNS-rebinding defence, extended with `AXIOM_ALLOWED_HOSTS`), same-origin check on writes, HTTP Basic authentication with constant-time comparison (`/api/v1/health` stays open for probes), body-size limit, and CSP, `X-Frame-Options`, `nosniff` and `Referrer-Policy` headers on every response.
* **Scaling model:** one process, one worker, one SQLite file. AXIOM is built for a team-sized test service, not as a multi-tenant SaaS: run one container per team or environment.
