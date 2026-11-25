# AXIOM Architecture

AXIOM is one local process: a FastAPI backend (API, worker, SQLite) serving a pre-built React single-page UI. No external service is required.

```
Canonical Authorization Specification (docs/IR_SPEC.md)
                    |
                    v
            Canonical Policy IR (JSON, checksummed)
                    |
        +-----------+-------------------------------+
        |                                           |
        v                                           v
 Independent Oracle                       Policy implementations
 (tree interpreter)                       (all behind one Adapter interface)
        |                                   |  Built-in reference A (bytecode VM)
        |                                   |  Built-in reference B (SQL over SQLite)
        |                                   |  Seeded-fault and equivalent variants
        |                                   |  External adapters (process / http)
        +-----------------+-----------------+
                          |
                          v
                Differential Executor  <----  Boundary / Property / Metamorphic Generator
                          |
                          v
               Divergence Detection (findings)
                          |
                          v
                Witness Minimization
                          |
                          v
          SQLite persistence -> REST API -> UI, Reports
```

## Rules that keep the comparison meaningful
1. The oracle and each built-in implementation are separate code paths that share only IR data classes and the canonical serializer; `docs/INDEPENDENCE.md` lists the tests that enforce this. Neither implementation calls the oracle.
2. Implementations A and B do not import each other or any shared evaluation helper.
3. External adapters receive the canonical IR and a state/action, and return ALLOW, DENY or ERROR. AXIOM never needs their source or their application.
4. Groq is optional and never takes part in a decision, an equivalence judgement, or a benchmark number.

## Components
| Component | Responsibility | Spec |
|---|---|---|
| IR layer | schema, static validation, canonicalization, checksum | `IR_SPEC.md` |
| Oracle | deterministic evaluation with decision trace | `IR_SPEC.md`, `INDEPENDENCE.md` |
| Adapter layer | uniform `evaluate` interface; built-in, process, http adapters | `ADAPTER_PROTOCOL.md` |
| Generators | boundary targets from the IR, random, metamorphic follow-ups | `METAMORPHIC_RELATIONS.md`, `EXPERIMENT_PROTOCOL.md` |
| Differential executor | runs cases, classifies outcomes, enforces timeouts and budgets | `ADAPTER_PROTOCOL.md` |
| Minimizer | reduces a divergent case | `MINIMIZER_SPEC.md` |
| Fault library and benchmark runner | frozen manifest, trials, metrics | `EXPERIMENT_PROTOCOL.md`, `08_BENCHMARK_SPECIFICATION.md` |
| Persistence | SQLite schema and migrations | `05_BACKEND_SCHEMA.md` |
| API | REST, OpenAPI | `09_API_CONTRACT.md`, `contracts/openapi.yaml` |
| UI | nine pages | `03_APP_FLOW.md`, `04_UI_UX_DESIGN_BRIEF.md`, `FRONTEND_BACKEND_ALIGNMENT.md` |
| Optional provider client | Groq calls for drafts, scenario candidates, explanations | `API_KEYS.md` |
