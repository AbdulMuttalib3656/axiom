# AXIOM — Limitations

* A run with no divergence is evidence about the sampled cases, not a proof of agreement.
* The oracle is a reading of `IR_SPEC.md`, not a formally verified artifact. The built-in implementations and the oracle share one author; correlated misreadings of the specification are possible. The 88 conformance vectors, exhaustive small-domain agreement and a different execution substrate (SQL) reduce but do not remove this risk.
* The conformance vectors were written by hand from the specification and cross-checked with a throwaway evaluator that is deliberately not included. They pin boundary decisions; they are not a proof.
* Seeded faults are authored by the tool's author. T1 faults are expected to be easy for boundary generation, so strategy claims are limited to T2/T3 faults and to the three benchmark policies.
* H2 (auditability) is not measured; only witness size is.
* Exhaustive agreement holds only on declared small domains.
* The IR is small by design (no floats, string operations, nested structures or delegation chains). Real systems using richer features cannot be fully expressed; adapters declare unsupported operations and are skipped for such policies.
* External adapters are exercised through the contract only; AXIOM cannot see their internals, and an adapter that translates the IR incorrectly is indistinguishable from an adapter with a real authorization bug.
* Authentication is a single shared HTTP Basic credential (`AXIOM_AUTH`): no user accounts, roles or audit trail. Without it AXIOM serves only loopback. It is a team-sized service, not a multi-tenant one.
* `ERROR` outcomes are excluded from detection metrics and may hide adapter bugs that surface as errors; they are always reported separately.
* The prior-art list is a verified selection, not a systematic survey.

## Implementation limitations (recorded at build time)
* The policy editor is a JSON editor with live validation and a read-only readable view of the rules; there is no form-based rule builder.
* The UI is verified by integration tests against the real backend in a simulated DOM, and by `scripts/demo_tour.py` in real Chromium (Playwright) at 390–1440 px widths. Other browsers (Firefox, Safari) and screen readers were not tested.
* Metamorphic relation MR7 permutes rule order only (conditions within a rule are not permuted). Metamorphic-violation findings are recorded but cannot be minimized; minimization applies to semantic divergences on non-metamorphic cases.
* The generators and the seeded faults were developed by the same author. During development the boundary generator was tuned using a probe of fault first-detection ordinals (seed 1, 3,000 cases) **before** the manifest was frozen; benchmark results for the boundary strategy are therefore likely optimistic relative to unseen faults.
* The benchmark ran on a single-CPU machine; timing figures are specific to it. Boundary-coverage and policy-feature-coverage metrics are not implemented and show as not measured. Ablation A4 (Groq scenarios) was not executed.
* Faults are policy mutations or input misreadings applied to the reference engines (`backend/axiom/faults/`), not independently written implementations.
* The Groq code paths were not exercised against the live service during the build (no key); they are covered only by the not-configured behavior and input validation.
* The Docker image was built and run on Docker Desktop (Windows host, Linux container). The release workflow smoke-tests the image (health, 401/200 with Basic auth, OPA present); a deployment on a cloud host was not performed.
* The OPA adapter's IR → Rego translation was written by the same author as the oracle, from the same specification, so a shared misreading of the specification is still possible. The decision itself is made by Open Policy Agent, an independent engine. Results with `--translation naive` show that AXIOM detects specific plausible mistakes; they do not measure how often such mistakes occur in practice.
