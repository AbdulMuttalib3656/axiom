# AXIOM Adapter Protocol — `axiom-adapter/1` (NORMATIVE)

Machine-readable schemas: `schemas/adapter_wire.schema.json`. `contracts/adapter_contract.md` is the one-page statement of intent; this document is the full contract.

## 1. Adapter kinds

| Kind | Transport | Use |
|---|---|---|
| `builtin` | in-process Python class implementing `Adapter` ABC | the shipped independent implementations A and B, fault variants |
| `process` | child process, newline-delimited JSON on stdin/stdout, one request per line | external systems in any language, sandbox-friendly |
| `http` | HTTP/1.1 + JSON | external services |

All three speak the same message shapes. `builtin` adapters are exercised through the same serialization boundary in tests (round-trip through JSON) so wire bugs cannot hide.

## 2. Messages

1. `GET /manifest` (or `{"cmd":"manifest"}` for `process`) → `manifest`. AXIOM refuses to select an adapter whose `ir_versions` does not include the policy's `ir_version`, or whose `unsupported_ops` intersects the ops used by the policy (recorded as `skipped: unsupported`, not as divergence).
2. `POST /load` (only if `policy_binding = load_then_evaluate`) with the canonical IR and its checksum. The adapter translates the IR into whatever native policy form it uses **inside its own code**. That translation is part of the system under test.
3. `POST /evaluate` → `outcome ∈ {ALLOW, DENY, ERROR}`. With `per_request` binding the request carries the full policy; otherwise only `policy_checksum`.

## 3. Outcomes and error taxonomy

`ERROR` is a first-class outcome, **never** coerced to `DENY`.

| Source | Recorded as |
|---|---|
| adapter returns `ERROR` (`UNSUPPORTED_FEATURE`, `INVALID_INPUT`, `INTERNAL`) | `adapter_error` finding class, `error_kind` as given |
| timeout / connection refused / crash / non-JSON / schema-violating response / oversized response | `adapter_error`, `error_kind = TRANSPORT` or `PROTOCOL` |
| `ALLOW`/`DENY` that differs from the oracle | `semantic_divergence` |

`adapter_error` cases are excluded from the numerator **and** denominator of detection and false-divergence metrics and reported separately. A high error rate marks the adapter run `partial`.

Fail-closed note: AXIOM's own enforcement-like behavior is irrelevant (it is not a gateway). Treating `ERROR` as `DENY` would hide a fail-open/fail-closed difference, so the distinction is preserved and surfaced.

## 4. Determinism and side effects

The manifest declares `deterministic` and `side_effects` (`none | local_only | external_declared`). AXIOM runs each case once; for adapters declaring `deterministic: false`, it re-runs a divergent case 3 times and records `reproducible` as `reproduced | flaky | not_reproduced`. An adapter declaring `external_declared` is never run without an explicit per-experiment acknowledgement checkbox/API flag, stored with the experiment.

## 5. Limits (defaults, configurable only downwards)

per-call timeout 2 s (max 10 s); request ≤ 1 MiB; response ≤ 64 KiB; `metadata` ≤ 2 KiB after truncation; ≤ 5 adapters per experiment.

## 6. HTTP adapter security (SSRF and secret hygiene)

* Default allowlist: `127.0.0.1`, `::1`, `localhost`. Other hosts only via `AXIOM_ADAPTER_ALLOWED_HOSTS` (comma-separated exact hostnames/IPs) set by the operator, never by an API caller.
* Resolve the hostname once at registration and at each run start; connect to the resolved IP; reject if it falls in link-local (`169.254.0.0/16`, `fe80::/10`), metadata endpoints, unspecified, or multicast ranges, **even if** allowlisted by name. Re-check after resolution (DNS-rebinding defense).
* No redirects followed. Only `http`/`https`. No credentials in URLs.
* Auth: adapter config stores the **name** of an environment variable holding a bearer token (`auth_env_var`), never the token. Tokens are never logged, never persisted, never forwarded to other hosts.
* `process` adapters: the command is an argv array (no shell), working directory restricted to a configured adapters directory, environment scrubbed to an allowlist, CPU/wall-time and output-size limits enforced; document that this is not a security sandbox against hostile code. Treat all adapters as untrusted for data handling (validate every response) but trusted-by-operator for execution.

## 7. Reference adapters (shipped)

* `ref_vm` — compiles the IR to a postfix instruction sequence executed by a small stack VM. 
* `ref_sql` — compiles predicates/aggregates to SQL executed against an in-memory SQLite database loaded with the case's history/approvals.
* `faulty_*` — derived from the above by independently authored fault injection (see `EXPERIMENT_PROTOCOL.md`).
* `http_reference_server` — a minimal HTTP server wrapping `ref_vm` to demonstrate and test the HTTP path end-to-end, plus the adapter authoring guide in `docs/ADAPTER_AUTHORING_GUIDE.md`.

## 8. Registration

1. `registerAdapter` (`POST /adapters`) with `name`, `kind` (`http` or `process`) and `config` (endpoint, or argv + working directory; optional `auth_env_var` name; `timeout_ms`).
2. AXIOM validates the configuration (allowlist and address checks for `http`; argv and directory checks for `process`), fetches the manifest, validates it against `schemas/adapter_wire.schema.json`, and stores the adapter with `health = unknown`.
3. `checkAdapter` (`POST /adapters/{id}/check`) runs the manifest check and the conformance vectors that the adapter's `ir_versions` and `unsupported_ops` allow; it records `healthy` (all pass), `degraded` (reachable, some vectors fail or it is slow) or `unreachable`, with per-vector failures.
4. The adapter is selectable in experiments only while `enabled = true`. Adapters with `side_effects = external_declared` additionally require the experiment to carry `acknowledge_external_side_effects = true`.

## 9. How an experiment invokes an adapter

For each experiment the worker (a) loads the stored canonical IR, (b) for `load_then_evaluate` adapters sends `/load` once and verifies the returned checksum, (c) evaluates each generated case against the oracle first and then against each adapter sequentially, one request at a time per adapter, with the experiment's per-call timeout, (d) never retries a failed call (a retry could hide flakiness), (e) records the result. Cases are independent: every request carries the full state, and an adapter must not depend on anything from a previous request.

## 10. Persistence of adapter results

Each (case, adapter) pair stores one `adapter_results` row: `outcome`, `error_kind`/`error_message` when `ERROR`, `duration_us`, and the adapter's `metadata` (≤ 2 KiB, after truncation). The experiment stores a snapshot of each adapter (name, version, manifest, config without secrets) in `experiment_adapters.snapshot_json`, so later changes to the adapter do not change what the result means. Findings are derived from these rows: `semantic_divergence` when both outcomes are ALLOW/DENY and differ, `adapter_error` when the adapter outcome is `ERROR`.

## 11. Versioning and compatibility

`protocol_version` is `axiom-adapter/1`. A change that removes or reinterprets a field requires `axiom-adapter/2`; additive optional fields keep `/1`. An adapter's `ir_versions` states which IR versions it understands. AXIOM refuses to select an adapter for a policy whose `ir_version` is not listed or whose operations intersect `unsupported_ops` (reported as `skipped: unsupported`, not as divergence).

## 12. Test isolation expectations

Point AXIOM only at test or staging instances. Adapters must be deterministic for a fixed request where the target system is deterministic, must not mutate production data, must declare any side effect, and must not depend on state left by earlier requests. For adapters declaring `deterministic: false`, AXIOM re-runs a divergent case three times and records `reproducibility`. Timeouts are enforced by AXIOM; an adapter that hangs yields `ERROR(TRANSPORT)`.

## 13. Security considerations

See §6 and `11_SECURITY.md`: allowlisted hosts, resolved-address checks, no redirects, token variable *names* only, strict response validation, size caps, scrubbed process environment.
