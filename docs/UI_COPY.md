# AXIOM — UI Copy (NORMATIVE)

All visible strings are plain, literal and written the way an engineer would write them. They describe what the system does. Strings below are the source of truth; implementation keeps them in one `copy.ts` so they can be audited.

## Banned phrases (a test greps source and built bundle for these, case-insensitive)
`unlock`, `supercharge`, `seamless`, `next-generation`, `cutting-edge`, `revolutioniz`, `transform your`, `intelligent insights`, `powerful insights`, `AI-powered`, `command center`, `leverage`, `game-chang`, `effortless`, `at your fingertips`, `security score`, `welcome back`, `✨`. The words "AI" and "model" may appear only on the optional Groq actions and in Settings, e.g. "Draft from description (Groq)".

## Global
| Place | Text |
|---|---|
| Product name in rail | AXIOM |
| Rail items | Overview · Policies · Experiments · Results · Witnesses · Comparison · Adapters · Settings |
| Generic request failure | Request failed. {message} |
| Retry button | Retry |
| Loading | Loading… |
| Optional-action footnote (Groq) | Output is a candidate. The oracle decides ALLOW/DENY. |

## Overview
Title: Overview. Section titles: Policies · Experiments · Findings · Adapters · System.
Empty: "No policies yet." / "No experiments have been run yet." / "No findings." / "No external adapters registered." 
System rows: "API: ok", "Database: schema {n}", "Worker: idle | running {experiment}", "Groq: configured | not configured".

## Policies
Title: Policies. Buttons: New policy · Save as new version · Validate · Evaluate case · Delete policy · Download IR. Search placeholder: "Filter by name". Empty: "No policies yet. Create one to start." Validation OK: "Valid. {n} rules, checksum {first 12}." Validation error row: "{path}: {message}". Delete dialog: "Delete {name} and its {n} versions? This cannot be undone." Groq action: "Draft from description (Groq)". Draft notice: "Candidate policy. Not verified. Review and validate before saving."

## Experiments
Builder title: New experiment. Fields: Name · Policy · Version · Adapters · Strategy (Random, Boundary, Boundary + metamorphic) · Seed · Number of cases · Boundary families (Numeric, Aggregate, Temporal, Approval, Ordering, Binding) · Metamorphic relations · Minimize witnesses · Strict direction · Reduce policy too · Per-call timeout (ms). Buttons: Create · Create and run · Add suggested scenarios (Groq). Hints: "Same policy version, adapters, strategy, seed and number of cases give the same cases." / "At most {max} cases and {n} adapters." Empty adapters: "No enabled adapters. Register one under Adapters." External side-effect checkbox: "This adapter declares side effects. I confirm it points at a test environment."
Run view: status labels Queued · Running · Completed · Failed · Cancelled; phase labels Generating cases · Evaluating · Minimizing · Finalizing; counters "Cases {done} of {total}", "Differing {n}", "Adapter errors {n}", "Elapsed {time}". Buttons: Start · Cancel · Reproduce · Delete experiment. Failure: "Run failed: {error}". Interrupted: "The server stopped while this experiment was running."

## Results
Tabs: Cases · Findings · Metrics · Reports · Benchmarks. Columns (Cases): # · Origin · Oracle · {adapter} · Differs · Witness. Filters: "Differing only", Adapter, Origin, Oracle outcome, "Has witness". Empty: "No cases match these filters." Metrics empty: "No metrics yet. Run the experiment." Metric states: Configured · Executed · Measured · Not measured. Finding classes: "Decision differs from oracle", "Metamorphic relation violated", "Adapter error", "Oracle inconsistency". Directions: "Adapter allows, oracle denies" / "Adapter denies, oracle allows". Reports: Generate report (JSON, Markdown, HTML) · Download. Finding action: Explain finding (Groq). Benchmarks: "Run benchmark" · "Manifest hash differs from benchmarks/MANIFEST.sha256. Results will be marked post hoc." · "Post hoc" badge.
No-divergence note: "No differing cases in {n} sampled cases. This is not a proof that the implementations agree."

## Witnesses
Title: Witnesses. Empty: "No witness yet. Minimize a finding to create one." Buttons: Minimize · Reproduce · Copy as JSON. Labels: Original · Minimized · Oracle trace · Adapter outcome · Size {before} → {after} · Evaluations {n} · 1-minimal · Stopped at budget · Minimal in searched space · Reproduced (3/3) · Flaky ({k}/3) · Not reproduced. Warning when not reproduced: "This case no longer reproduces the difference."

## Comparison
Title: Comparison. Empty: "Select an experiment with at least two adapters." Cell text: "{agree} agree · {differ} differ · {error} error".

## Adapters
Title: Adapters. Buttons: Register adapter · Test connection · Enable · Disable · Remove. Fields: Name · Kind (HTTP, Process) · Endpoint · Command · Token variable name · Timeout (ms). Help: "Enter the name of the environment variable that holds the token, not the token." Categories: Reference · Seeded fault · Equivalent variant · External. Health: Unknown · Healthy · Degraded · Unreachable. Check result: "Conformance {passed} of {total} vectors." Errors: "Host {host} is not allowed. Add it to AXIOM_ADAPTER_ALLOWED_HOSTS." Empty: "No external adapters registered."

## Settings
Title: Settings. Rows: Version · IR version · Adapter protocol · Python · Platform · Database file · Bind address · Limits · Allowed adapter hosts · Groq: "Configured ({model})" / "Not configured. Core features do not need it." · Theme: Dark / Light.
