# API Keys and Local Configuration

## 1. Core AXIOM needs no key
Installation, backend, frontend, policy creation and validation, the oracle, implementations A and B, differential testing, generation, boundary and metamorphic testing, witness minimization, the fault library, experiments, benchmarks, persistence, reports, API, UI and tests all run locally with no key and no network.

## 2. Groq is optional
The only supported optional provider is Groq. Nothing else is called.

## 3. What Groq is used for
1. Policy drafting: turn a plain-language description into a **candidate** IR (`POST /ai/policy-draft`). The candidate is always re-validated against `IR_SPEC.md` and labelled unverified.
2. Candidate scenarios: propose states/actions for a policy version (`POST /ai/scenario-candidates`). They are validated structurally and judged by the oracle like any other case.
3. Explanation: a plain-language explanation of a finding (`POST /ai/explain-finding`), grounded on the stored oracle trace and the two outcomes.

Groq is **never** used to decide ALLOW/DENY, to act as the oracle, to judge whether two implementations are equivalent, to produce research results, or to run a benchmark. Benchmarks never call it.

## 4. What you change locally
```
Copy-Item .env.example .env        # PowerShell
cp .env.example .env               # macOS / Linux
```
Edit `.env` and replace the placeholder:
```
GROQ_API_KEY=YOUR_GROQ_API_KEY_HERE
```
Restart the backend. Only do this if you want the optional features.

## 5. If the key is missing
Everything core works. `GET /providers/status` reports `configured: false`; Settings shows "Not configured"; the three optional actions are not shown in the UI; the three optional endpoints answer `503 provider_not_configured`. The placeholder text itself counts as not configured. If the key is wrong or Groq is unreachable the endpoint answers `502 provider_error` and nothing else is affected.

## 6. Secrets
No real key is ever committed or packaged. `.env` is git-ignored and excluded from the ZIP; `.env.example` contains only the placeholder above. The key is read from the environment at call time, never stored in the database, never logged, never returned by the API. The model used is a constant chosen at build time from Groq's current model list and shown in Settings.
