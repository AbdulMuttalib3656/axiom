# AXIOM — Application Flow

Nine pages. Each action named here has a contract in `FRONTEND_BACKEND_ALIGNMENT.md`. All visible text comes from `UI_COPY.md`.

## Navigation
Left rail: Overview · Policies · Experiments · Results · Witnesses · Comparison · Adapters · Settings. (Policy Workspace = "Policies", Experiment Builder + Experiment Run = "Experiments", Witness Explorer = "Witnesses", Policy Comparison = "Comparison", Adapter Management = "Adapters".)

## First launch
Overview shows zero counts, system status, and two plain actions: "Create a policy" and "Review built-in adapters". No sample results are shown.

## Flows
1. **Create and validate a policy.** Policies → New policy → editor opens with a structured rule editor and the canonical IR panel → validation runs as you edit (`validatePolicy`) → Save as new version (`createPolicyVersion`). Optional: "Draft from description" when Groq is configured; the result is always re-validated and labelled unverified.
2. **Try a single case.** In the editor, choose a state and action, select adapters, Evaluate (`evaluateCase`): shows the oracle decision with its trace and each adapter's decision. Nothing is saved.
3. **Register an external adapter.** Adapters → Register → name, kind (http/process), endpoint or command, optional token variable name → manifest fetched → Test connection runs conformance vectors → Enable.
4. **Configure and run an experiment.** Experiments → New → policy version, adapters (1–5), strategy, seed, case count, boundary families, metamorphic relations, witness minimization settings → Create (or Create and run). The Run view polls progress; Cancel is available while running.
5. **Review results.** Results → Cases (filter to diverging cases), Findings, Metrics, Reports, Benchmarks. A case opens in a side panel with state, action, oracle trace and every adapter's outcome.
6. **Inspect a witness.** From a finding choose Minimize → Witness view shows original versus minimized case, changed fields, oracle trace, adapter outcome and reproduction status; Reproduce re-runs it three times.
7. **Compare implementations.** Comparison → select an experiment → agreement matrix against the oracle and pairwise → click a cell to list those cases.
8. **Export.** Results → Reports → Generate (json/md/html) → Download.
9. **Reproduce an experiment.** Experiment Run → Reproduce creates a linked experiment with the same configuration and seed; once run, the page states whether the results are identical.
10. **Benchmark.** Results → Benchmarks → Run benchmark (frozen manifest) → suite progress → tier metrics with intervals, per-fault table, false-divergence counts. A hash mismatch blocks the run unless "post hoc" is chosen, which labels every result post hoc.

## States
Loading, empty, failure and execution states per page are defined in `FRONTEND_BACKEND_ALIGNMENT.md` ("Screen states") and the strings in `UI_COPY.md`. Progress shown is the persisted progress returned by `getProgress`; it is never simulated.
