# AXIOM — Security Requirements (NORMATIVE)

AXIOM is a local tool that parses untrusted policies and untrusted adapter output and may call adapters over a network. Each threat below must map to an executed test (Phase 11).

| Threat | Control | Test |
|---|---|---|
| Code execution through policies or state | IR is data; evaluation is a fixed interpreter/compiler with no `eval`, `exec`, `pickle`, `yaml.load`, shell or dynamic imports; YAML only via `safe_load`; SQL in `ref_sql` is generated with bound parameters over an in-memory database | static scan (forbidden calls) + hostile-input tests |
| Policy bombs | caps on size, depth, nodes, rules, constants; no recursion in IR; history ≤ 50 makes `seq` ≤ 2,500 pair checks | limit tests at cap and cap+1 |
| Experiment resource exhaustion | case, wall-time, adapter, minimizer budgets; one running experiment | limit tests; cancel test |
| SSRF through adapter registration | loopback-only default; operator allowlist `AXIOM_ADAPTER_ALLOWED_HOSTS`; resolved-IP checks against link-local, metadata, unspecified, multicast; no redirects; re-check on each run start | tests with `169.254.169.254`, `localhost` variants, redirect server, rebinding simulation |
| Cross-site and DNS-rebinding requests to the local API | `Host` allowlist; `Origin` check on state-changing requests; JSON-only bodies; no wildcard CORS | tests with forged Host/Origin |
| Hostile adapter output | strict response schema, size caps, `ERROR` (never `DENY`) on any violation, metadata truncation, HTML escaping in the UI (no `dangerouslySetInnerHTML`) | malformed/oversized/XSS-string adapter tests; UI test |
| Process adapters | argv array (no shell), restricted working directory, scrubbed environment, time and output limits; documented as not a sandbox | tests with hostile argv strings |
| Secrets | adapters store a variable *name*; `GROQ_API_KEY` read from the environment at call time; never persisted, logged or returned; `.env` excluded from the ZIP | redaction test; package scan |
| Path traversal | report names and paths are server-generated; no user-supplied paths are opened | tests with `..`, absolute paths |
| Injection into the database | parameterized queries only; sort fields from allowlists | sort/filter fuzz test |
| Supply chain | lock files; `pip-audit` and `npm audit` outputs saved to `evidence/` or recorded `NOT RUN` | audit step |
| Misleading outputs | Groq output labelled candidate, re-validated, never used as a decision | UI and API tests |

Logging: structured, request-id tagged, no request bodies containing policy values at INFO, no tokens, no environment values.
