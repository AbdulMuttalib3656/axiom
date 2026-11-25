# Frontend ↔ Backend Alignment (NORMATIVE)

Every UI operation below maps to an operation in `contracts/openapi.yaml`, the handler that serves it (`backend/axiom/api/handlers.py`), the generated client function (`frontend/src/api/client.ts`) and a database table in `docs/05_BACKEND_SCHEMA.md`. This table is generated from the same operation list as `docs/09_API_CONTRACT.md`. **Status** `Implemented` means the page calls the endpoint through the generated client and the pair is exercised by tests (see Evidence below).

The shipped UI uses no mock data: the frontend tests run against the real backend (`frontend/tests/globalSetup.ts` starts `python -m axiom`). Screen states are listed in the next section; all visible strings live in `frontend/src/copy.ts`.

## Overview

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Counts, recent experiments, recent findings, adapter list, system status | Open page | `getOverview` — GET `/api/v1/overview` | - | `Overview` | policies, policy_versions, adapters, experiments, findings, witnesses | Implemented |
| Navigation to experiment / finding | client-side | (none) | - | - | - (Client-side route using ids returned by getOverview.) | Implemented |

## Policy Workspace

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Draft from description (shown only when configured) | Open page | `getProviderStatus` — GET `/api/v1/providers/status` | - | `ProviderStatus` | - (environment) | Implemented |
| Policy list | Open page, search, sort, page | `listPolicies` — GET `/api/v1/policies` | query `q`, `sort`, `limit`, `cursor` | `PolicyPage` | policies, policy_versions (counts) | Implemented |
| New policy | Submit form | `createPolicy` — POST `/api/v1/policies` | `PolicyCreate` | `Policy` | policies | Implemented |
| Policy header | Select policy | `getPolicy` — GET `/api/v1/policies/{policy_id}` | - | `Policy` | policies, policy_versions | Implemented |
| Rename / edit description | Save | `updatePolicy` — PATCH `/api/v1/policies/{policy_id}` | `PolicyUpdate` | `Policy` | policies | Implemented |
| Delete policy | Confirm dialog | `deletePolicy` — DELETE `/api/v1/policies/{policy_id}` | - | `(204 no body)` | policies, policy_versions, experiments (reference check) | Implemented |
| Version history | Select policy | `listPolicyVersions` — GET `/api/v1/policies/{policy_id}/versions` | query `sort`, `limit`, `cursor` | `PolicyVersionPage` | policy_versions | Implemented |
| Save as new version | Save | `createPolicyVersion` — POST `/api/v1/policies/{policy_id}/versions` | `PolicyVersionCreate` | `PolicyVersion` | policy_versions | Implemented |
| Canonical IR panel; open a version | Select version | `getPolicyVersion` — GET `/api/v1/policy-versions/{version_id}` | - | `PolicyVersion` | policy_versions | Implemented |
| Download IR (client-side file save) | Click download | `getPolicyVersion` — GET `/api/v1/policy-versions/{version_id}` | - | `PolicyVersion` | policy_versions | Implemented |
| Live validation and error list | Edit (debounced 400 ms) | `validatePolicy` — POST `/api/v1/policies/validate` | `ValidateRequest` | `ValidationResult` | - | Implemented |
| Evaluate a single case against selected adapters | Run | `evaluateCase` — POST `/api/v1/policy-versions/{version_id}/evaluate` | `EvaluateRequest` | `EvaluateResult` | policy_versions, adapters | Implemented |
| Draft from description | Click | `draftPolicy` — POST `/api/v1/ai/policy-draft` | `PolicyDraftRequest` | `PolicyDraft` | - | Implemented |
| Adapter selector for single-case evaluate | Open evaluate panel | `listAdapters` — GET `/api/v1/adapters` | query `kind`, `category`, `enabled`, `sort`, `limit`, `cursor` | `AdapterPage` | adapters | Implemented |
| Download IR file | client-side | (none) | - | - | - (Save the IR returned by getPolicyVersion as `<policy>-v<N>.json` (browser download, no endpoint).) | Implemented |
| Version diff | client-side | (none) | - | - | - (Compare two versions already fetched via getPolicyVersion; rendered client-side.) | Implemented |

## Experiment Builder

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Suggested scenarios (Groq, shown only when configured) | Open page | `getProviderStatus` — GET `/api/v1/providers/status` | - | `ProviderStatus` | - (environment) | Implemented |
| Policy picker | Open page | `listPolicies` — GET `/api/v1/policies` | query `q`, `sort`, `limit`, `cursor` | `PolicyPage` | policies, policy_versions (counts) | Implemented |
| Version picker | Select policy | `listPolicyVersions` — GET `/api/v1/policies/{policy_id}/versions` | query `sort`, `limit`, `cursor` | `PolicyVersionPage` | policy_versions | Implemented |
| Add suggested scenarios (Groq) | Click | `suggestScenarios` — POST `/api/v1/ai/scenario-candidates` | `ScenarioCandidatesRequest` | `ScenarioCandidates` | policy_versions | Implemented |
| Adapter picker (enabled only) | Open page | `listAdapters` — GET `/api/v1/adapters` | query `kind`, `category`, `enabled`, `sort`, `limit`, `cursor` | `AdapterPage` | adapters | Implemented |
| Create experiment | Submit | `createExperiment` — POST `/api/v1/experiments` | `ExperimentCreate` | `Experiment` | experiments, experiment_adapters, experiment_cases (supplied) | Implemented |
| Create and run | Submit then run | `createExperiment` — POST `/api/v1/experiments` | `ExperimentCreate` | `Experiment` | experiments, experiment_adapters, experiment_cases (supplied) | Implemented |
| Create and run | Submit then run | `runExperiment` — POST `/api/v1/experiments/{experiment_id}/run` | - | `Progress` | experiments, experiment_cases, adapter_results, findings, witnesses, experiment_metrics | Implemented |

## Experiment Run

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Experiment list | Open page, filter, sort | `listExperiments` — GET `/api/v1/experiments` | query `status`, `policy_id`, `sort`, `limit`, `cursor` | `ExperimentPage` | experiments, policy_versions, policies | Implemented |
| Experiment header and configuration | Select experiment | `getExperiment` — GET `/api/v1/experiments/{experiment_id}` | - | `Experiment` | experiments, experiment_adapters, policy_versions | Implemented |
| Start | Click | `runExperiment` — POST `/api/v1/experiments/{experiment_id}/run` | - | `Progress` | experiments, experiment_cases, adapter_results, findings, witnesses, experiment_metrics | Implemented |
| Cancel | Click | `cancelExperiment` — POST `/api/v1/experiments/{experiment_id}/cancel` | - | `Progress` | experiments | Implemented |
| Progress and live counters | Poll every 1 s while running | `getProgress` — GET `/api/v1/experiments/{experiment_id}/progress` | - | `Progress` | experiments | Implemented |
| Delete experiment | Confirm dialog | `deleteExperiment` — DELETE `/api/v1/experiments/{experiment_id}` | - | `(204 no body)` | experiments, experiment_cases, adapter_results, findings, witnesses, reports, experiment_metrics | Implemented |
| Reproduce | Click | `reproduceExperiment` — POST `/api/v1/experiments/{experiment_id}/reproduce` | - | `Experiment` | experiments, experiment_adapters | Implemented |

## Results

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Explain finding (shown only when configured) | Open finding | `getProviderStatus` — GET `/api/v1/providers/status` | - | `ProviderStatus` | - (environment) | Implemented |
| Explain finding | Click | `explainFinding` — POST `/api/v1/ai/explain-finding` | `ExplainRequest` | `Explanation` | findings, experiment_cases, adapter_results | Implemented |
| Experiment selector | Open page | `listExperiments` — GET `/api/v1/experiments` | query `status`, `policy_id`, `sort`, `limit`, `cursor` | `ExperimentPage` | experiments, policy_versions, policies | Implemented |
| Header | Select experiment | `getExperiment` — GET `/api/v1/experiments/{experiment_id}` | - | `Experiment` | experiments, experiment_adapters, policy_versions | Implemented |
| Cases table | Open tab, filter, sort, page | `listCases` — GET `/api/v1/experiments/{experiment_id}/cases` | query `diverges`, `adapter_id`, `origin`, `oracle_outcome`, `has_witness`, `sort`, `limit`, `cursor` | `CasePage` | experiment_cases, adapter_results, findings, witnesses | Implemented |
| Case detail | Select row | `getCase` — GET `/api/v1/cases/{case_id}` | - | `CaseDetail` | experiment_cases, adapter_results, findings | Implemented |
| Metrics tab | Open tab | `getExperimentMetrics` — GET `/api/v1/experiments/{experiment_id}/metrics` | - | `MetricList` | experiment_metrics | Implemented |
| Reports tab | Open tab | `listReports` — GET `/api/v1/experiments/{experiment_id}/reports` | query `sort`, `limit`, `cursor` | `ReportPage` | reports | Implemented |
| Generate report | Click | `createReport` — POST `/api/v1/experiments/{experiment_id}/reports` | `ReportCreate` | `Report` | reports, experiments, findings, witnesses, experiment_metrics | Implemented |
| Download report | Click | `downloadReport` — GET `/api/v1/reports/{report_id}/download` | - | `file` | reports | Implemented |
| Findings tab | Open tab, filter, sort | `listFindings` — GET `/api/v1/findings` | query `experiment_id`, `class`, `adapter_id`, `direction`, `has_witness`, `sort`, `limit`, `cursor` | `FindingPage` | findings, experiment_cases, adapters, witnesses | Implemented |
| Finding detail | Select finding | `getFinding` — GET `/api/v1/findings/{finding_id}` | - | `FindingDetail` | findings, experiment_cases, adapter_results, witnesses | Implemented |
| Minimize from finding | Click | `minimizeFinding` — POST `/api/v1/findings/{finding_id}/minimize` | `MinimizeRequest` | `Witness` | witnesses, findings, experiment_cases | Implemented |
| Run benchmark | Click | `runBenchmark` — POST `/api/v1/benchmarks/run` | `BenchmarkRun` | `BenchmarkSuite` | benchmark_suites, benchmark_trials, experiments, experiment_metrics | Implemented |
| Benchmarks tab | Open tab | `listBenchmarkSuites` — GET `/api/v1/benchmarks/suites` | query `sort`, `limit`, `cursor` | `SuitePage` | benchmark_suites | Implemented |
| Suite detail, progress (poll 2 s while running) | Select suite | `getBenchmarkSuite` — GET `/api/v1/benchmarks/suites/{suite_id}` | - | `BenchmarkSuiteDetail` | benchmark_suites, benchmark_trials, experiment_metrics | Implemented |
| Cancel benchmark | Click | `cancelBenchmark` — POST `/api/v1/benchmarks/suites/{suite_id}/cancel` | - | `BenchmarkSuite` | benchmark_suites | Implemented |
| Column visibility, density | client-side | (none) | - | - | - (Stored in browser local storage; no server state.) | Implemented |

## Witness Explorer

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Finding picker (has_witness filter) | Open page | `listFindings` — GET `/api/v1/findings` | query `experiment_id`, `class`, `adapter_id`, `direction`, `has_witness`, `sort`, `limit`, `cursor` | `FindingPage` | findings, experiment_cases, adapters, witnesses | Implemented |
| Finding detail | Select finding | `getFinding` — GET `/api/v1/findings/{finding_id}` | - | `FindingDetail` | findings, experiment_cases, adapter_results, witnesses | Implemented |
| Minimize | Click | `minimizeFinding` — POST `/api/v1/findings/{finding_id}/minimize` | `MinimizeRequest` | `Witness` | witnesses, findings, experiment_cases | Implemented |
| Witness view | Select witness | `getWitness` — GET `/api/v1/witnesses/{witness_id}` | - | `Witness` | witnesses, findings, experiment_cases | Implemented |
| Reproduce | Click | `reproduceWitness` — POST `/api/v1/witnesses/{witness_id}/reproduce` | - | `Witness` | witnesses | Implemented |
| Copy case as JSON / curl | client-side | (none) | - | - | - (Serialises data already returned by getWitness / getCase.) | Implemented |
| Changed-fields diff rendering | client-side | (none) | - | - | - (Rendered from `Witness.changes` (computed server-side); client only formats.) | Implemented |

## Policy Comparison

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Experiment selector | Open page | `listExperiments` — GET `/api/v1/experiments` | query `status`, `policy_id`, `sort`, `limit`, `cursor` | `ExperimentPage` | experiments, policy_versions, policies | Implemented |
| Drill-down from a matrix cell | Click cell | `listCases` — GET `/api/v1/experiments/{experiment_id}/cases` | query `diverges`, `adapter_id`, `origin`, `oracle_outcome`, `has_witness`, `sort`, `limit`, `cursor` | `CasePage` | experiment_cases, adapter_results, findings, witnesses | Implemented |
| Agreement matrix | Open page | `getComparison` — GET `/api/v1/experiments/{experiment_id}/comparison` | - | `Comparison` | adapter_results, experiment_cases | Implemented |

## Adapter Management

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Adapter list | Open page, filter, sort | `listAdapters` — GET `/api/v1/adapters` | query `kind`, `category`, `enabled`, `sort`, `limit`, `cursor` | `AdapterPage` | adapters | Implemented |
| Register adapter | Submit form | `registerAdapter` — POST `/api/v1/adapters` | `AdapterRegister` | `Adapter` | adapters | Implemented |
| Adapter details | Select row | `getAdapter` — GET `/api/v1/adapters/{adapter_id}` | - | `Adapter` | adapters | Implemented |
| Enable / disable | Toggle | `updateAdapter` — PATCH `/api/v1/adapters/{adapter_id}` | `AdapterUpdate` | `Adapter` | adapters | Implemented |
| Remove adapter | Confirm dialog | `deleteAdapter` — DELETE `/api/v1/adapters/{adapter_id}` | - | `(204 no body)` | adapters, experiment_adapters (reference check) | Implemented |
| Test connection | Click | `checkAdapter` — POST `/api/v1/adapters/{adapter_id}/check` | - | `AdapterCheckResult` | adapters | Implemented |

## Settings

| Frontend Feature | UI Action | API Endpoint | Request Schema | Response Schema | Database Source | Status |
|---|---|---|---|---|---|---|
| Runtime status | Open page | `getHealth` — GET `/api/v1/health` | - | `Health` | schema_migrations (infrastructure), experiments.status | Implemented |
| Version, runtime, limits | Open page | `getConfig` — GET `/api/v1/config` | - | `Config` | - (process config) | Implemented |
| Groq status | Open page | `getProviderStatus` — GET `/api/v1/providers/status` | - | `ProviderStatus` | - (environment) | Implemented |
| Theme (dark / light) | client-side | (none) | - | - | - (Stored in browser local storage; no server state.) | Implemented |

## Screen states

| Screen | Loading | Empty | Failure | Execution states shown |
|---|---|---|---|---|
| Overview | skeleton rows while `getOverview` pending | "No experiments have been run yet." and "No policies yet." when counts are 0 | error banner with the API `error.message` and a Retry button | experiment status from `ExperimentStatus` |
| Policy Workspace | list skeleton; editor disabled until `getPolicyVersion` returns | "No policies yet. Create one to start." | inline validation list from `ValidationResult.errors`; request errors in a banner | - |
| Experiment Builder | pickers disabled until `listPolicies`/`listAdapters` return | "No enabled adapters. Register one under Adapters." when `listAdapters(enabled=true)` is empty | `validation_error` / `limit_exceeded` details mapped to fields by `details[].path` | - |
| Experiment Run | skeleton until `getExperiment` | "No experiments." | `failed` status shows `Experiment.error`; `interrupted` shown when `error='interrupted'` | `queued`, `running` (with `Progress.phase`), `completed`, `failed`, `cancelled` |
| Results | table skeleton | "No cases match these filters." / "No metrics yet. Run the experiment." (rows with status `not_measured`) | banner + Retry | `partial` badge when `Experiment.partial` |
| Witness Explorer | pane skeletons | "No witness yet. Minimize a finding to create one." | `not_reproduced` shown prominently; minimizer errors as banner | `Witness.minimality`, `reproduction_status` |
| Policy Comparison | matrix skeleton | "Select an experiment with at least two adapters." | banner + Retry | - |
| Adapter Management | table skeleton | "No external adapters registered." (built-ins listed separately) | `adapter_not_allowed` / `adapter_unreachable` shown inline on the form | `AdapterHealth` |
| Settings | skeleton | - | banner | - |

## Lists: filters, sorting, pagination (UI controls ↔ query parameters)

| List | UI controls | Query parameters | Default sort |
|---|---|---|---|
| `listPolicies` | search box, sort menu | `q`, `sort`, `limit`, `cursor` | `updated_at:desc` |
| `listPolicyVersions` | none (version list) | `sort`, `limit`, `cursor` | `version:desc` |
| `listAdapters` | kind, category, enabled toggles; sort menu | `kind`, `category`, `enabled`, `sort` | `name:asc` |
| `listExperiments` | status and policy filters; sort menu | `status`, `policy_id`, `sort` | `created_at:desc` |
| `listCases` | diverges toggle, adapter, origin, oracle outcome, has-witness; column sort | `diverges`, `adapter_id`, `origin`, `oracle_outcome`, `has_witness`, `sort` | `ordinal:asc` |
| `listFindings` | experiment, class, adapter, direction, has-witness; sort menu | `experiment_id`, `class`, `adapter_id`, `direction`, `has_witness`, `sort` | `created_at:desc` |
| `listReports` | none | `sort` | `created_at:desc` |
| `listBenchmarkSuites` | none | `sort` | `created_at:desc` |

Tables that can exceed a few hundred rows (`listCases`, `listFindings`) use cursor pagination with a virtualised list; the UI never loads the full result set.

## Enumerations: UI labels ↔ API values

| API value | UI label |
|---|---|
| `ALLOW` | Allow |
| `DENY` | Deny |
| `ERROR` | Error |
| `semantic_divergence` | Decision differs from oracle |
| `metamorphic_violation` | Metamorphic relation violated |
| `adapter_error` | Adapter error |
| `oracle_inconsistency` | Oracle inconsistency |
| `over_permissive` | Adapter allows, oracle denies |
| `over_restrictive` | Adapter denies, oracle allows |
| `queued` | Queued |
| `running` | Running |
| `completed` | Completed |
| `failed` | Failed |
| `cancelled` | Cancelled |
| `boundary_mr` | Boundary + metamorphic |
| `reference` | Reference |
| `seeded_fault` | Seeded fault |
| `equivalent_variant` | Equivalent variant |
| `external` | External |
| `one_minimal` | 1-minimal |
| `budget_exhausted` | Stopped at budget |
| `minimal_in_searched_space` | Minimal in searched space |
| `not_reproduced` | Not reproduced |
| `not_checked` | Not checked |
| `configured` | Configured |
| `executed` | Executed |
| `measured` | Measured |
| `not_measured` | Not measured |

## Reverse check: endpoints with no screen

None. Every operation above has at least one consumer listed in the per-page tables.

## Evidence

* `backend/tests/test_alignment.py`: every operation in this document exists in `contracts/openapi.yaml`, has a registered handler and a route, and every operation in the contract appears here; the served `/api/v1/openapi.json` equals the contract file; every handler response is validated against its response schema while tests run.
* `frontend/tests/static.test.ts`: the generated client exposes exactly the contract's 47 operations and every operation has a page consumer (the report download is a link to `downloadReport`); no banned phrases, no placeholder data in the UI source.
* `frontend/tests/e2e.test.tsx`: pages rendered against the real backend show empty states on a fresh database, then real data (policies, versions, a seeded-fault experiment, findings, witnesses, comparison, progress) created through the API.
* `docs/09_API_CONTRACT.md` and `contracts/openapi.yaml` are generated from the same operation list as this file; regenerate the client with `python scripts/gen_client.py`.
