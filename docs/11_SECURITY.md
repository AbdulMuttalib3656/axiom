# AXIOM — Security Requirements (NORMATIVE)

AXIOM parses untrusted policies and untrusted adapter output, may call adapters over a network, and can be deployed for a team. Each threat below maps to a control and to an executed test.

| Threat | Control | Test |
|---|---|---|
| Code execution through policies or state | IR is data; evaluation is a fixed interpreter/compiler with no `eval`, `exec`, `pickle`, `yaml.load`, shell or dynamic imports; YAML only via `safe_load`; SQL in `ref_sql` is generated with bound parameters over an in-memory database | static scan (forbidden calls) + hostile-input tests |
| Policy bombs | caps on size, depth, nodes, rules, constants; no recursion in IR; history ≤ 50 makes `seq` ≤ 2,500 pair checks | limit tests at cap and cap+1 |
| Experiment resource exhaustion | case, wall-time, adapter, minimizer budgets; one running experiment | limit tests; cancel test |
| SSRF through adapter registration | loopback-only default; operator allowlist `AXIOM_ADAPTER_ALLOWED_HOSTS`; resolved-IP checks against link-local, metadata, unspecified, multicast; no redirects; re-check on each run start | tests with `169.254.169.254`, `localhost` variants, redirect server, rebinding simulation |
| Unauthorized access to a deployed instance | optional HTTP Basic auth (`AXIOM_AUTH`, constant-time comparison, password ≥ 8 characters; `/api/v1/health` exempt for probes); startup refuses a non-loopback bind without auth unless `AXIOM_ALLOW_UNAUTHENTICATED=1`; terminate TLS at a reverse proxy | `test_basic_auth_protects_ui_and_api_but_not_health`, `test_unsafe_exposure_is_refused` |
| Clickjacking, script injection, referrer leaks | `Content-Security-Policy` (`script-src 'self'`, `frame-ancestors 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` on every response | `test_security_headers_on_every_response`; real-browser tour under the CSP |
| Cross-site and DNS-rebinding requests to the local API | `Host` allowlist; `Origin` check on state-changing requests; JSON-only bodies; no wildcard CORS | tests with forged Host/Origin |
| Hostile adapter output | strict response schema, size caps, `ERROR` (never `DENY`) on any violation, metadata truncation, HTML escaping in the UI (no `dangerouslySetInnerHTML`) | malformed/oversized/XSS-string adapter tests; UI test |
| Process adapters | argv array (no shell), restricted working directory, scrubbed environment, time and output limits; documented as not a sandbox | tests with hostile argv strings |
| Secrets | adapters store a variable *name*; `GROQ_API_KEY` read from the environment at call time; never persisted, logged or returned; `.env` excluded from the ZIP | redaction test; package scan |
| Path traversal | report names and paths are server-generated; no user-supplied paths are opened | tests with `..`, absolute paths |
| Injection into the database | parameterized queries only; sort fields from allowlists | sort/filter fuzz test |
| Supply chain | pinned `requirements*.txt` and `package-lock.json`; run `pip-audit` and `npm audit` before a release | release checklist |
| Misleading outputs | Groq output labelled candidate, re-validated, never used as a decision | UI and API tests |

Logging: structured, request-id tagged, no request bodies containing policy values at INFO, no tokens, no environment values.
