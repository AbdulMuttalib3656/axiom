# AXIOM — Product Requirements

## 1. What AXIOM is
AXIOM is a standalone, local-first workbench for finding **semantic divergence** between authorization implementations. A user defines an authorization policy in a small canonical form, runs it against several implementations, and gets reproducible evidence of every case where an implementation's ALLOW/DENY decision differs from an independent reference decision, reduced to the smallest case that still shows the difference.

It is for engineers who write or review authorization logic for services and AI-agent tool layers and want to know whether the code they shipped does what the stated policy says, especially at boundaries (limits, expiry, ordering, aggregation, resource binding).

## 2. Problem
Authorization requirements are usually written once in prose and then implemented several times (service code, a policy engine, a gateway, an agent tool filter). Differences hide at boundaries: `<=` versus `<`, inclusive versus exclusive expiry, a window that includes or excludes the edge event, an approval bound to the wrong resource. Example-based tests rarely probe these systematically.

## 3. Users and primary workflow
Primary user: a security or backend engineer. Workflow:
1. Create a policy and validate it (Policy Workspace).
2. Pick implementations: built-in reference implementations, seeded-fault variants, or an external system through the Adapter Protocol (Adapter Management).
3. Configure and run an experiment: strategy, seed, case budget, boundary and metamorphic generation, witness minimization (Experiment Builder, Experiment Run).
4. Review matching and diverging cases (Results, Policy Comparison).
5. Inspect the minimized witness, reproduce it, and export a report (Witness Explorer, Results).

## 4. Scope
In scope: canonical policy IR with explicit semantics; independent deterministic oracle; two independent built-in implementations; external Adapter Protocol; differential execution; boundary-directed and random generation; metamorphic checks; witness minimization; seeded-fault and equivalent-variant benchmark with a frozen manifest; persistence; REST API; web UI; reports; local installation with no API key.

Out of scope: enforcing authorization in production; discovering policies from traffic; natural-language requirements as ground truth; proving implementations correct; multi-user accounts; hosted deployment; specific commercial platform integrations.

## 5. Functional requirements (testable)
| ID | Requirement | Verified by |
|---|---|---|
| F1 | Create, edit (as new immutable versions), validate and inspect canonical IR of policies | Phase 2 tests, UI test |
| F2 | Oracle passes all 88 conformance vectors in `conformance/` | Phase 3 gate |
| F3 | Implementations A and B pass all vectors independently and satisfy the independence gates | Phase 4 gate |
| F4 | Differential run reports each divergence with direction (adapter allows, oracle denies / reverse), seed, case and timing | Phase 5 tests |
| F5 | Boundary generation covers numeric, aggregate, temporal, approval, ordering and binding boundaries derived from the policy | Phase 6 tests |
| F6 | Metamorphic relations apply only when their static applicability check passes | Phase 6 tests |
| F7 | Witness minimization returns a valid, 1-minimal (or budget-stopped) reproducible witness | Phase 7 property tests |
| F8 | An external system can be registered through the Adapter Protocol and used in an experiment | Phase 10 tests |
| F9 | Experiments are reproducible from stored configuration and seed | Phase 5/13 tests |
| F10 | Core features run without any API key; with the key missing, optional features are hidden and the API answers `503 provider_not_configured` | Phase 8/11 tests |
| F11 | Every UI operation is backed by a documented endpoint (`docs/FRONTEND_BACKEND_ALIGNMENT.md`) | Phase 9 tests |
| F12 | Benchmark results are produced only from the frozen manifest and persisted rows | Phase 12 |

## 6. Non-functional requirements
Runs on Windows, macOS and Linux (Windows-first scripts); Python ≥ 3.11; no network needed at runtime; bounded experiments (see `docs/RUNTIME_AND_LIMITS.md`); safe parsing, no `eval`/`exec`; deterministic given seed, manifest and code revision; logs free of secrets.

## 7. Success criteria
A fresh install on a clean machine completes the Phase 13 golden path: define a policy, run an equivalent implementation (no divergence), run a seeded-fault implementation (divergence found), minimize the witness to a one-screen case, reproduce it, and view all of it in the UI backed by stored rows. This is an engineering acceptance test, not a research result.

## 8. Non-claims
AXIOM does not prove security or correctness, does not claim to be the first differential tester for authorization, and a run with no divergence is evidence about the sampled cases only.
