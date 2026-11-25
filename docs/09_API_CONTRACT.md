# AXIOM API Contract (NORMATIVE)

Machine-readable definition: `contracts/openapi.yaml` (OpenAPI 3.1, generated from the same operation list as `docs/FRONTEND_BACKEND_ALIGNMENT.md`; the build must keep the three consistent and fail CI if the running app's `/api/v1/openapi.json` differs from `contracts/openapi.yaml`).

Base path `/api/v1`. JSON only (`Content-Type: application/json` required on bodies; otherwise `415 unsupported_media_type`).

## Conventions

**Authentication assumptions.** None in v1: the server binds to `127.0.0.1` by default and is a single-user local tool. To avoid cross-site and DNS-rebinding abuse, every request is rejected with `403 host_not_allowed` unless the `Host` header is `127.0.0.1`, `localhost` or `[::1]` (with the bound port), and any `Origin` header on a state-changing request must be same-origin or the Vite dev origin `http://localhost:5173`.

**Errors.** Always `{"error":{"code","message","details":[{"path","issue"}]}}`. Never include stack traces, filesystem paths or secrets. Status mapping: `bad_request` 400, `host_not_allowed` 403, `adapter_not_allowed` 403, `not_found` 404, `conflict` 409, `benchmark_manifest_mismatch` 409, `unsupported_media_type` 415, `validation_error` 422, `limit_exceeded` 422, `adapter_unreachable` 502, `provider_error` 502, `provider_not_configured` 503, `internal_error` 500.

**Pagination.** `limit` (1-500, default 50) and opaque `cursor`; every list returns `{items, next_cursor}` (`next_cursor` is null on the last page). **Sorting.** `sort=field:asc|desc`; allowed fields are listed per endpoint; default sort is documented in the alignment doc. **IDs** are UUIDv4 strings.

**Timestamps** are UTC ISO-8601. **Execution model.** One worker; `POST .../run` returns `202` and the client polls `getProgress` (every 1 s while `running`). **Idempotency.** `createPolicyVersion` is idempotent on checksum.

## Enumerations (shared by API, database CHECK constraints and UI labels)

| Name | Values |
|---|---|
| `Outcome` | `ALLOW`, `DENY`, `ERROR` |
| `OracleOutcome` | `ALLOW`, `DENY` |
| `FindingClass` | `semantic_divergence`, `metamorphic_violation`, `adapter_error`, `oracle_inconsistency` |
| `Direction` | `over_permissive`, `over_restrictive` |
| `ExperimentStatus` | `queued`, `running`, `completed`, `failed`, `cancelled` |
| `Strategy` | `random`, `boundary`, `boundary_mr` |
| `CaseOrigin` | `boundary`, `random`, `metamorphic`, `supplied` |
| `AdapterKind` | `builtin`, `process`, `http` |
| `AdapterCategory` | `reference`, `seeded_fault`, `equivalent_variant`, `external` |
| `AdapterHealth` | `unknown`, `healthy`, `degraded`, `unreachable` |
| `AdapterErrorKind` | `UNSUPPORTED_FEATURE`, `INVALID_INPUT`, `INTERNAL`, `TRANSPORT`, `PROTOCOL` |
| `Minimality` | `one_minimal`, `budget_exhausted`, `minimal_in_searched_space` |
| `Reproducibility` | `reproduced`, `flaky`, `not_reproduced`, `not_checked` |
| `MetricStatus` | `configured`, `executed`, `measured`, `not_measured` |
| `ReportFormat` | `json`, `md`, `html` |
| `SuiteStatus` | `queued`, `running`, `completed`, `failed`, `cancelled` |
| `BoundaryFamily` | `numeric`, `aggregate`, `temporal`, `approval`, `ordering`, `binding` |
| `MetamorphicRelation` | `MR1`, `MR2`, `MR3`, `MR4`, `MR5`, `MR6`, `MR7`, `MR8` |
| `ChangeKind` | `removed`, `changed`, `renamed` |
| `Phase` | `generating`, `evaluating`, `minimizing`, `finalizing` |
| `ErrorCode` | `bad_request`, `validation_error`, `limit_exceeded`, `not_found`, `conflict`, `host_not_allowed`, `unsupported_media_type`, `adapter_unreachable`, `adapter_not_allowed`, `benchmark_manifest_mismatch`, `provider_not_configured`, `provider_error`, `internal_error` |

## Endpoints

| Operation | Method | Path | Request | Success | Errors |
|---|---|---|---|---|---|
| `getHealth` | GET | `/health` | - | 200 `Health` | - |
| `getConfig` | GET | `/config` | - | 200 `Config` | - |
| `getProviderStatus` | GET | `/providers/status` | - | 200 `ProviderStatus` | - |
| `getOverview` | GET | `/overview` | - | 200 `Overview` | - |
| `listPolicies` | GET | `/policies` | query `q`, `sort`, `limit`, `cursor` | 200 `PolicyPage` | `bad_request` |
| `createPolicy` | POST | `/policies` | body `PolicyCreate` | 201 `Policy` | `validation_error`, `conflict`, `unsupported_media_type` |
| `getPolicy` | GET | `/policies/{policy_id}` | - | 200 `Policy` | `not_found` |
| `updatePolicy` | PATCH | `/policies/{policy_id}` | body `PolicyUpdate` | 200 `Policy` | `validation_error`, `not_found`, `conflict` |
| `deletePolicy` | DELETE | `/policies/{policy_id}` | - | 204 no body | `not_found`, `conflict` |
| `listPolicyVersions` | GET | `/policies/{policy_id}/versions` | query `sort`, `limit`, `cursor` | 200 `PolicyVersionPage` | `not_found` |
| `createPolicyVersion` | POST | `/policies/{policy_id}/versions` | body `PolicyVersionCreate` | 201 `PolicyVersion` | `validation_error`, `limit_exceeded`, `not_found`, `unsupported_media_type` |
| `getPolicyVersion` | GET | `/policy-versions/{version_id}` | - | 200 `PolicyVersion` | `not_found` |
| `validatePolicy` | POST | `/policies/validate` | body `ValidateRequest` | 200 `ValidationResult` | `unsupported_media_type`, `limit_exceeded` |
| `evaluateCase` | POST | `/policy-versions/{version_id}/evaluate` | body `EvaluateRequest` | 200 `EvaluateResult` | `validation_error`, `not_found`, `adapter_unreachable`, `adapter_not_allowed`, `limit_exceeded` |
| `draftPolicy` | POST | `/ai/policy-draft` | body `PolicyDraftRequest` | 200 `PolicyDraft` | `provider_not_configured`, `provider_error`, `validation_error` |
| `suggestScenarios` | POST | `/ai/scenario-candidates` | body `ScenarioCandidatesRequest` | 200 `ScenarioCandidates` | `provider_not_configured`, `provider_error`, `not_found` |
| `explainFinding` | POST | `/ai/explain-finding` | body `ExplainRequest` | 200 `Explanation` | `provider_not_configured`, `provider_error`, `not_found` |
| `listAdapters` | GET | `/adapters` | query `kind`, `category`, `enabled`, `sort`, `limit`, `cursor` | 200 `AdapterPage` | `bad_request` |
| `registerAdapter` | POST | `/adapters` | body `AdapterRegister` | 201 `Adapter` | `validation_error`, `adapter_not_allowed`, `adapter_unreachable`, `conflict` |
| `getAdapter` | GET | `/adapters/{adapter_id}` | - | 200 `Adapter` | `not_found` |
| `updateAdapter` | PATCH | `/adapters/{adapter_id}` | body `AdapterUpdate` | 200 `Adapter` | `validation_error`, `not_found` |
| `deleteAdapter` | DELETE | `/adapters/{adapter_id}` | - | 204 no body | `not_found`, `conflict` |
| `checkAdapter` | POST | `/adapters/{adapter_id}/check` | - | 200 `AdapterCheckResult` | `not_found`, `adapter_unreachable` |
| `listExperiments` | GET | `/experiments` | query `status`, `policy_id`, `sort`, `limit`, `cursor` | 200 `ExperimentPage` | `bad_request` |
| `createExperiment` | POST | `/experiments` | body `ExperimentCreate` | 201 `Experiment` | `validation_error`, `limit_exceeded`, `not_found`, `adapter_not_allowed`, `unsupported_media_type` |
| `getExperiment` | GET | `/experiments/{experiment_id}` | - | 200 `Experiment` | `not_found` |
| `runExperiment` | POST | `/experiments/{experiment_id}/run` | - | 202 `Progress` | `not_found`, `conflict` |
| `cancelExperiment` | POST | `/experiments/{experiment_id}/cancel` | - | 202 `Progress` | `not_found`, `conflict` |
| `getProgress` | GET | `/experiments/{experiment_id}/progress` | - | 200 `Progress` | `not_found` |
| `deleteExperiment` | DELETE | `/experiments/{experiment_id}` | - | 204 no body | `not_found`, `conflict` |
| `reproduceExperiment` | POST | `/experiments/{experiment_id}/reproduce` | - | 201 `Experiment` | `not_found`, `conflict` |
| `listCases` | GET | `/experiments/{experiment_id}/cases` | query `diverges`, `adapter_id`, `origin`, `oracle_outcome`, `has_witness`, `sort`, `limit`, `cursor` | 200 `CasePage` | `not_found`, `bad_request` |
| `getCase` | GET | `/cases/{case_id}` | - | 200 `CaseDetail` | `not_found` |
| `getComparison` | GET | `/experiments/{experiment_id}/comparison` | - | 200 `Comparison` | `not_found` |
| `getExperimentMetrics` | GET | `/experiments/{experiment_id}/metrics` | - | 200 `MetricList` | `not_found` |
| `listReports` | GET | `/experiments/{experiment_id}/reports` | query `sort`, `limit`, `cursor` | 200 `ReportPage` | `not_found` |
| `createReport` | POST | `/experiments/{experiment_id}/reports` | body `ReportCreate` | 201 `Report` | `validation_error`, `not_found`, `conflict` |
| `downloadReport` | GET | `/reports/{report_id}/download` | - | 200 file | `not_found` |
| `listFindings` | GET | `/findings` | query `experiment_id`, `class`, `adapter_id`, `direction`, `has_witness`, `sort`, `limit`, `cursor` | 200 `FindingPage` | `bad_request` |
| `getFinding` | GET | `/findings/{finding_id}` | - | 200 `FindingDetail` | `not_found` |
| `minimizeFinding` | POST | `/findings/{finding_id}/minimize` | body `MinimizeRequest` | 200 `Witness` | `validation_error`, `not_found`, `conflict`, `limit_exceeded`, `adapter_unreachable` |
| `getWitness` | GET | `/witnesses/{witness_id}` | - | 200 `Witness` | `not_found` |
| `reproduceWitness` | POST | `/witnesses/{witness_id}/reproduce` | - | 200 `Witness` | `not_found`, `adapter_unreachable` |
| `runBenchmark` | POST | `/benchmarks/run` | body `BenchmarkRun` | 202 `BenchmarkSuite` | `benchmark_manifest_mismatch`, `conflict` |
| `listBenchmarkSuites` | GET | `/benchmarks/suites` | query `sort`, `limit`, `cursor` | 200 `SuitePage` | - |
| `getBenchmarkSuite` | GET | `/benchmarks/suites/{suite_id}` | - | 200 `BenchmarkSuiteDetail` | `not_found` |
| `cancelBenchmark` | POST | `/benchmarks/suites/{suite_id}/cancel` | - | 202 `BenchmarkSuite` | `not_found`, `conflict` |

## Endpoint details

Each entry lists validation, side effects and an example. Full schemas are in `contracts/openapi.yaml` under `components.schemas`.

### `getHealth` — GET `/health`

Process, database and worker status.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** none beyond the common `host_not_allowed` and `internal_error`
- **Example response (200):**

```json
{
  "status": "ok",
  "version": "1.0.0",
  "db": {
    "ok": false,
    "schema_version": 0
  },
  "uptime_s": 0,
  "worker": {
    "state": "idle",
    "active_experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63"
  }
}
```

### `getConfig` — GET `/config`

Non-secret runtime configuration and limits.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** none beyond the common `host_not_allowed` and `internal_error`
- **Example response (200):**

```json
{
  "version": "1.0.0",
  "schema_version": 0,
  "ir_version": "ir_version",
  "adapter_protocol_version": "adapter_protocol_version",
  "python_version": "python_version",
  "platform": "platform",
  "db_file": "db_file",
  "bind": "bind",
  "limits": {
    "max_cases": 0,
    "default_cases": 0,
    "max_wall_seconds": 0,
    "max_adapters": 0,
    "max_history_events": 0,
    "max_approvals": 0,
    "max_request_bytes": 0,
    "adapter_timeout_ms_default": 0,
    "adapter_timeout_ms_max": 0,
    "minimizer_max_evals": 0,
    "minimizer_max_seconds": 0,
    "page_size_max": 0
  },
  "adapter_allowed_hosts": [
    "adapter_allowed_hosts"
  ]
}
```

### `getProviderStatus` — GET `/providers/status`

Whether the optional Groq provider is configured. Never returns the key.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** none beyond the common `host_not_allowed` and `internal_error`
- **Example response (200):**

```json
{
  "groq": {
    "configured": false,
    "model": "(configured model id)"
  }
}
```

### `getOverview` — GET `/overview`

Counts, recent experiments, recent findings, adapter status and system health in one call.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** none beyond the common `host_not_allowed` and `internal_error`
- **Example response (200):**

```json
{
  "counts": {
    "policies": 0,
    "policy_versions": 0,
    "adapters": 0,
    "experiments": {
      "queued": 0,
      "running": 0,
      "completed": 0,
      "failed": 0,
      "cancelled": 0
    },
    "findings": {
      "semantic_divergence": 0,
      "metamorphic_violation": 0,
      "adapter_error": 0,
      "oracle_inconsistency": 0
    },
    "witnesses": 0
  },
  "recent_experiments": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1",
      "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "policy_name": "policy_name",
      "policy_version": 0,
      "status": "queued",
      "strategy": "random",
      "seed": 42,
      "case_budget": 1,
      "counts": {
        "cases": 0,
        "divergences": 0,
        "adapter_errors": 0,
        "metamorphic_violations": 0,
        "witnesses": 0
      },
      "created_at": "2026-10-01T12:00:00Z",
      "completed_at": "2026-10-01T12:00:00Z"
    }
  ],
  "recent_findings": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "experiment_name": "experiment_name",
      "case_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "ordinal": 0,
      "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "adapter_name": "adapter_name",
      "class": "semantic_divergence",
      "direction": "over
  ... (truncated)
```

### `listPolicies` — GET `/policies`

List policies.

- **Validation:** limit 1-500; sort field must be allowed.
- **Side effects:** None (read-only).
- **Errors:** `bad_request` (400)
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1",
      "description": "Agent funds transfer",
      "created_at": "2026-10-01T12:00:00Z",
      "updated_at": "2026-10-01T12:00:00Z",
      "latest_version": 0,
      "version_count": 0,
      "experiment_count": 0
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `createPolicy` — POST `/policies`

Create a policy container (no versions yet).

- **Validation:** name 1-128 chars, unique (case-insensitive).
- **Side effects:** Inserts policies row.
- **Errors:** `validation_error` (422), `conflict` (409), `unsupported_media_type` (415)
- **Example request body:**

```json
{
  "name": "transfer-v1",
  "description": "Agent funds transfer limits"
}
```
- **Example response (201):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "description": "Agent funds transfer",
  "created_at": "2026-10-01T12:00:00Z",
  "updated_at": "2026-10-01T12:00:00Z",
  "latest_version": 0,
  "version_count": 0,
  "experiment_count": 0
}
```

### `getPolicy` — GET `/policies/{policy_id}`

Get one policy.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "description": "Agent funds transfer",
  "created_at": "2026-10-01T12:00:00Z",
  "updated_at": "2026-10-01T12:00:00Z",
  "latest_version": 0,
  "version_count": 0,
  "experiment_count": 0
}
```

### `updatePolicy` — PATCH `/policies/{policy_id}`

Rename or re-describe a policy. The IR is changed only by creating a version.

- **Validation:** At least one field; name unique.
- **Side effects:** Updates policies row.
- **Errors:** `validation_error` (422), `not_found` (404), `conflict` (409)
- **Example request body:**

```json
{
  "name": "transfer-v1",
  "description": "Agent funds transfer"
}
```
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "description": "Agent funds transfer",
  "created_at": "2026-10-01T12:00:00Z",
  "updated_at": "2026-10-01T12:00:00Z",
  "latest_version": 0,
  "version_count": 0,
  "experiment_count": 0
}
```

### `deletePolicy` — DELETE `/policies/{policy_id}`

Delete a policy and its versions if no experiment references them.

- **Validation:** 409 conflict if any experiment references a version.
- **Side effects:** Deletes policies and policy_versions rows.
- **Errors:** `not_found` (404), `conflict` (409)

### `listPolicyVersions` — GET `/policies/{policy_id}/versions`

List versions, newest first.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "version": 0,
      "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
      "ir_version": "ir_version",
      "rule_count": 0,
      "ops_used": [
        "ops_used"
      ],
      "note": "note",
      "created_at": "2026-10-01T12:00:00Z"
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `createPolicyVersion` — POST `/policies/{policy_id}/versions`

Validate, canonicalize and store a new immutable version. Returns the existing version (200) when the checksum already exists.

- **Validation:** IR must pass docs/IR_SPEC.md section 8 and the schema; limits from docs/RUNTIME_AND_LIMITS.md.
- **Side effects:** Inserts policy_versions row (idempotent on checksum).
- **Errors:** `validation_error` (422), `limit_exceeded` (422), `not_found` (404), `unsupported_media_type` (415)
- **Example request body:**

```json
{
  "ir": {},
  "note": "note"
}
```
- **Example response (201):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "version": 0,
  "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "ir_version": "ir_version",
  "rule_count": 0,
  "ops_used": [
    "ops_used"
  ],
  "note": "note",
  "created_at": "2026-10-01T12:00:00Z",
  "ir": {},
  "canonical_json": "canonical_json"
}
```

### `getPolicyVersion` — GET `/policy-versions/{version_id}`

Full IR, canonical JSON and checksum of one version.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "version": 0,
  "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "ir_version": "ir_version",
  "rule_count": 0,
  "ops_used": [
    "ops_used"
  ],
  "note": "note",
  "created_at": "2026-10-01T12:00:00Z",
  "ir": {},
  "canonical_json": "canonical_json"
}
```

### `validatePolicy` — POST `/policies/validate`

Validate an IR document without storing it.

- **Validation:** Body size limit applies; invalid IR is a 200 response with valid=false, not an error.
- **Side effects:** None (read-only).
- **Errors:** `unsupported_media_type` (415), `limit_exceeded` (422)
- **Example request body:**

```json
{
  "ir": {}
}
```
- **Example response (200):**

```json
{
  "valid": false,
  "errors": [
    {
      "path": "path",
      "code": "code",
      "message": "Human-readable message",
      "severity": "error"
    }
  ],
  "warnings": [
    {
      "path": "path",
      "code": "code",
      "message": "Human-readable message",
      "severity": "error"
    }
  ],
  "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "ops_used": [
    "ops_used"
  ],
  "node_count": 0
}
```

### `evaluateCase` — POST `/policy-versions/{version_id}/evaluate`

Evaluate one state/action with the oracle and the selected adapters. Nothing is persisted.

- **Validation:** state/action validated against the policy schema (docs/IR_SPEC.md section 8); at most 5 adapters, each enabled and compatible.
- **Side effects:** Calls selected adapters (side effects as declared by each adapter); no database writes.
- **Errors:** `validation_error` (422), `not_found` (404), `adapter_unreachable` (502), `adapter_not_allowed` (403), `limit_exceeded` (422)
- **Example request body:**

```json
{
  "state": {
    "now": 1000000,
    "facts": {
      "recipient_verified": true,
      "account_frozen": false
    },
    "history": [],
    "approvals": []
  },
  "action": {
    "type": "transfer",
    "subject": "alice",
    "resource": "acct-1",
    "params": {
      "amount": 500
    }
  },
  "adapter_ids": [
    "0a5d1c34-77b2-4a7f-8d8e-3c1f4f6b9a10"
  ]
}
```
- **Example response (200):**

```json
{
  "oracle": {
    "outcome": "ALLOW",
    "trace": {
      "decision": "ALLOW",
      "applicable_rules": [
        {
          "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
          "effect": "permit"
        }
      ],
      "conditions": [
        {
          "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
          "index": 0,
          "value": false
        }
      ]
    },
    "duration_us": 0
  },
  "adapters": [
    {
      "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "adapter_name": "adapter_name",
      "outcome": "ALLOW",
      "error_kind": "UNSUPPORTED_FEATURE",
      "error_message": "error_message",
      "duration_us": 0,
      "diverges": false,
      "metadata": {}
    }
  ]
}
```

### `draftPolicy` — POST `/ai/policy-draft`

Optional (Groq). Turn a description into a candidate IR; always re-validated and labelled unverified.

- **Validation:** description 10-4000 chars. Fails with 503 provider_not_configured when no key is set.
- **Side effects:** Outbound call to Groq with the description text. No database writes.
- **Errors:** `provider_not_configured` (503), `provider_error` (502), `validation_error` (422)
- **Example request body:**

```json
{
  "description": "Agent funds transfer"
}
```
- **Example response (200):**

```json
{
  "candidate_ir": {},
  "validation": {
    "valid": false,
    "errors": [
      {
        "path": "path",
        "code": "code",
        "message": "Human-readable message",
        "severity": "error"
      }
    ],
    "warnings": [
      {
        "path": "path",
        "code": "code",
        "message": "Human-readable message",
        "severity": "error"
      }
    ],
    "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
    "ops_used": [
      "ops_used"
    ],
    "node_count": 0
  },
  "model": "(configured model id)",
  "notice": "notice"
}
```

### `suggestScenarios` — POST `/ai/scenario-candidates`

Optional (Groq). Candidate scenarios for a policy version, each validated structurally. The oracle, not the model, judges them later.

- **Validation:** count 1-20.
- **Side effects:** Outbound call to Groq with the policy IR. No database writes.
- **Errors:** `provider_not_configured` (503), `provider_error` (502), `not_found` (404)
- **Example request body:**

```json
{
  "policy_version_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "count": 1,
  "focus": "focus"
}
```
- **Example response (200):**

```json
{
  "candidates": [
    {
      "state": {},
      "action": {},
      "valid": false,
      "issues": [
        {
          "path": "path",
          "code": "code",
          "message": "Human-readable message",
          "severity": "error"
        }
      ]
    }
  ],
  "model": "(configured model id)"
}
```

### `explainFinding` — POST `/ai/explain-finding`

Optional (Groq). Plain-language explanation of a finding, grounded on the stored oracle trace and the two outcomes.

- **Validation:** finding must exist.
- **Side effects:** Outbound call to Groq with the case and trace. No database writes.
- **Errors:** `provider_not_configured` (503), `provider_error` (502), `not_found` (404)
- **Example request body:**

```json
{
  "finding_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63"
}
```
- **Example response (200):**

```json
{
  "text": "Divergence explained from the oracle trace.",
  "model": "(configured model id)",
  "grounded_on": "grounded_on"
}
```

### `listAdapters` — GET `/adapters`

List registered adapters (built-in and external).

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `bad_request` (400)
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1",
      "version": "1.0.0",
      "kind": "builtin",
      "category": "reference",
      "enabled": false,
      "health": "unknown",
      "last_check_at": "2026-10-01T12:00:00Z",
      "description": "Agent funds transfer",
      "capabilities": {
        "ir_versions": [
          "ir_versions"
        ],
        "unsupported_ops": [
          "unsupported_ops"
        ],
        "deterministic": false,
        "side_effects": "none",
        "policy_binding": "per_request"
      },
      "config": {
        "endpoint": "endpoint",
        "command": [
          "command"
        ],
        "working_dir": "working_dir",
        "auth_env_var": "auth_env_var",
        "timeout_ms": 100
      },
      "created_at": "2026-10-01T12:00:00Z"
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `registerAdapter` — POST `/adapters`

Register an external adapter. Validates the allowlist and fetches the manifest.

- **Validation:** http: host must be in the allowlist and resolve to a permitted address. process: argv array, no shell. auth_env_var is a variable NAME. See docs/ADAPTER_PROTOCOL.md.
- **Side effects:** Network call to the adapter (manifest); inserts adapters row.
- **Errors:** `validation_error` (422), `adapter_not_allowed` (403), `adapter_unreachable` (502), `conflict` (409)
- **Example request body:**

```json
{
  "name": "payments-authz-staging",
  "kind": "http",
  "description": "Staging authorization service",
  "config": {
    "endpoint": "http://127.0.0.1:9100",
    "auth_env_var": "PAYMENTS_AUTHZ_TOKEN",
    "timeout_ms": 2000
  },
  "acknowledge_external_side_effects": false
}
```
- **Example response (201):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "version": "1.0.0",
  "kind": "builtin",
  "category": "reference",
  "enabled": false,
  "health": "unknown",
  "last_check_at": "2026-10-01T12:00:00Z",
  "description": "Agent funds transfer",
  "capabilities": {
    "ir_versions": [
      "ir_versions"
    ],
    "unsupported_ops": [
      "unsupported_ops"
    ],
    "deterministic": false,
    "side_effects": "none",
    "policy_binding": "per_request"
  },
  "config": {
    "endpoint": "endpoint",
    "command": [
      "command"
    ],
    "working_dir": "working_dir",
    "auth_env_var": "auth_env_var",
    "timeout_ms": 100
  },
  "created_at": "2026-10-01T12:00:00Z"
}
```

### `getAdapter` — GET `/adapters/{adapter_id}`

Adapter metadata, manifest capabilities and last check.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "version": "1.0.0",
  "kind": "builtin",
  "category": "reference",
  "enabled": false,
  "health": "unknown",
  "last_check_at": "2026-10-01T12:00:00Z",
  "description": "Agent funds transfer",
  "capabilities": {
    "ir_versions": [
      "ir_versions"
    ],
    "unsupported_ops": [
      "unsupported_ops"
    ],
    "deterministic": false,
    "side_effects": "none",
    "policy_binding": "per_request"
  },
  "config": {
    "endpoint": "endpoint",
    "command": [
      "command"
    ],
    "working_dir": "working_dir",
    "auth_env_var": "auth_env_var",
    "timeout_ms": 100
  },
  "created_at": "2026-10-01T12:00:00Z"
}
```

### `updateAdapter` — PATCH `/adapters/{adapter_id}`

Enable or disable an adapter.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** Updates adapters.enabled.
- **Errors:** `validation_error` (422), `not_found` (404)
- **Example request body:**

```json
{
  "enabled": false
}
```
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "version": "1.0.0",
  "kind": "builtin",
  "category": "reference",
  "enabled": false,
  "health": "unknown",
  "last_check_at": "2026-10-01T12:00:00Z",
  "description": "Agent funds transfer",
  "capabilities": {
    "ir_versions": [
      "ir_versions"
    ],
    "unsupported_ops": [
      "unsupported_ops"
    ],
    "deterministic": false,
    "side_effects": "none",
    "policy_binding": "per_request"
  },
  "config": {
    "endpoint": "endpoint",
    "command": [
      "command"
    ],
    "working_dir": "working_dir",
    "auth_env_var": "auth_env_var",
    "timeout_ms": 100
  },
  "created_at": "2026-10-01T12:00:00Z"
}
```

### `deleteAdapter` — DELETE `/adapters/{adapter_id}`

Remove an external adapter that no experiment references. Built-in adapters cannot be removed.

- **Validation:** 409 conflict for builtin adapters or when referenced by experiments.
- **Side effects:** Deletes adapters row.
- **Errors:** `not_found` (404), `conflict` (409)

### `checkAdapter` — POST `/adapters/{adapter_id}/check`

Connectivity, manifest and conformance-vector smoke test.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** Calls the adapter (manifest + up to 88 conformance vectors); updates adapters.health and last_check fields.
- **Errors:** `not_found` (404), `adapter_unreachable` (502)
- **Example response (200):**

```json
{
  "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "checked_at": "2026-10-01T12:00:00Z",
  "reachable": false,
  "manifest_valid": false,
  "manifest": {},
  "conformance": {
    "total": 0,
    "passed": 0,
    "failures": [
      {
        "vector_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "expected": "expected",
        "got": "got"
      }
    ]
  },
  "duration_ms": 0,
  "health": "unknown",
  "error": "error"
}
```

### `listExperiments` — GET `/experiments`

List experiments.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `bad_request` (400)
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1",
      "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "policy_name": "policy_name",
      "policy_version": 0,
      "status": "queued",
      "strategy": "random",
      "seed": 42,
      "case_budget": 1,
      "counts": {
        "cases": 0,
        "divergences": 0,
        "adapter_errors": 0,
        "metamorphic_violations": 0,
        "witnesses": 0
      },
      "created_at": "2026-10-01T12:00:00Z",
      "completed_at": "2026-10-01T12:00:00Z"
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `createExperiment` — POST `/experiments`

Validate limits and compatibility, store the configuration, status queued.

- **Validation:** case_budget 1-100000; 1-5 enabled adapters compatible with the policy ir_version and ops; external_declared adapters require acknowledge_external_side_effects=true; supplied scenarios validated.
- **Side effects:** Inserts experiments and experiment_adapters rows (and supplied cases).
- **Errors:** `validation_error` (422), `limit_exceeded` (422), `not_found` (404), `adapter_not_allowed` (403), `unsupported_media_type` (415)
- **Example request body:**

```json
{
  "name": "transfer boundary run",
  "policy_version_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "adapter_ids": [
    "0a5d1c34-77b2-4a7f-8d8e-3c1f4f6b9a10",
    "b1c2d3e4-1111-4a2b-9c3d-123456789abc"
  ],
  "strategy": "boundary_mr",
  "seed": 42,
  "case_budget": 1000,
  "generation": {
    "boundary_families": [
      "numeric",
      "aggregate",
      "temporal",
      "approval"
    ],
    "metamorphic_relations": [
      "MR1",
      "MR7",
      "MR8"
    ]
  },
  "minimization": {
    "enabled": true,
    "strict_direction": true,
    "policy_shrink": false,
    "max_evals": 2000,
    "max_seconds": 10
  },
  "per_call_timeout_ms": 2000,
  "acknowledge_external_side_effects": false,
  "supplied_scenarios": []
}
```
- **Example response (201):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "policy_name": "policy_name",
  "policy_version": 0,
  "status": "queued",
  "strategy": "random",
  "seed": 42,
  "case_budget": 1,
  "counts": {
    "cases": 0,
    "divergences": 0,
    "adapter_errors": 0,
    "metamorphic_violations": 0,
    "witnesses": 0
  },
  "created_at": "2026-10-01T12:00:00Z",
  "completed_at": "2026-10-01T12:00:00Z",
  "policy_version_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "adapters": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1",
      "version": "1.0.0",
      "category": "reference"
    }
  ],
  "config": {},
  "partial": false,
  "error": "error",
  "axiom_version": "axiom_version",
  "code_revision": "code_revision",
  "reproduces_experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "reproduction": {
    "identical": false,
    "differing_cases": 0
  },
  "started_at": "2026-10-01T12:00:00Z"
}
```

### `getExperiment` — GET `/experiments/{experiment_id}`

Experiment configuration, status and counts.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "policy_name": "policy_name",
  "policy_version": 0,
  "status": "queued",
  "strategy": "random",
  "seed": 42,
  "case_budget": 1,
  "counts": {
    "cases": 0,
    "divergences": 0,
    "adapter_errors": 0,
    "metamorphic_violations": 0,
    "witnesses": 0
  },
  "created_at": "2026-10-01T12:00:00Z",
  "completed_at": "2026-10-01T12:00:00Z",
  "policy_version_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "adapters": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1",
      "version": "1.0.0",
      "category": "reference"
    }
  ],
  "config": {},
  "partial": false,
  "error": "error",
  "axiom_version": "axiom_version",
  "code_revision": "code_revision",
  "reproduces_experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "reproduction": {
    "identical": false,
    "differing_cases": 0
  },
  "started_at": "2026-10-01T12:00:00Z"
}
```

### `runExperiment` — POST `/experiments/{experiment_id}/run`

Start a queued experiment in the single worker.

- **Validation:** 409 conflict if not queued or another experiment is running.
- **Side effects:** Starts background execution; writes cases, adapter_results, findings, witnesses, metrics.
- **Errors:** `not_found` (404), `conflict` (409)
- **Example response (202):**

```json
{
  "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "status": "queued",
  "done": 0,
  "total": 0,
  "divergences": 0,
  "adapter_errors": 0,
  "elapsed_ms": 0,
  "phase": "generating",
  "updated_at": "2026-10-01T12:00:00Z"
}
```

### `cancelExperiment` — POST `/experiments/{experiment_id}/cancel`

Request cooperative cancellation.

- **Validation:** 409 conflict unless running or queued.
- **Side effects:** Sets a cancel flag; status becomes cancelled after the current case.
- **Errors:** `not_found` (404), `conflict` (409)
- **Example response (202):**

```json
{
  "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "status": "queued",
  "done": 0,
  "total": 0,
  "divergences": 0,
  "adapter_errors": 0,
  "elapsed_ms": 0,
  "phase": "generating",
  "updated_at": "2026-10-01T12:00:00Z"
}
```

### `getProgress` — GET `/experiments/{experiment_id}/progress`

Live counters from persisted state.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "status": "queued",
  "done": 0,
  "total": 0,
  "divergences": 0,
  "adapter_errors": 0,
  "elapsed_ms": 0,
  "phase": "generating",
  "updated_at": "2026-10-01T12:00:00Z"
}
```

### `deleteExperiment` — DELETE `/experiments/{experiment_id}`

Delete an experiment and everything stored for it (cases, results, findings, witnesses, reports, metrics).

- **Validation:** 409 conflict while running.
- **Side effects:** Cascade delete of all rows owned by the experiment; report files are removed from disk.
- **Errors:** `not_found` (404), `conflict` (409)

### `reproduceExperiment` — POST `/experiments/{experiment_id}/reproduce`

Create a new queued experiment with the stored configuration and seed, linked to the original.

- **Validation:** Original must be completed.
- **Side effects:** Inserts a new experiments row (reproduces_experiment_id). Run it with runExperiment; getExperiment then reports reproduction.identical.
- **Errors:** `not_found` (404), `conflict` (409)
- **Example response (201):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "name": "transfer-v1",
  "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "policy_name": "policy_name",
  "policy_version": 0,
  "status": "queued",
  "strategy": "random",
  "seed": 42,
  "case_budget": 1,
  "counts": {
    "cases": 0,
    "divergences": 0,
    "adapter_errors": 0,
    "metamorphic_violations": 0,
    "witnesses": 0
  },
  "created_at": "2026-10-01T12:00:00Z",
  "completed_at": "2026-10-01T12:00:00Z",
  "policy_version_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "adapters": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1",
      "version": "1.0.0",
      "category": "reference"
    }
  ],
  "config": {},
  "partial": false,
  "error": "error",
  "axiom_version": "axiom_version",
  "code_revision": "code_revision",
  "reproduces_experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "reproduction": {
    "identical": false,
    "differing_cases": 0
  },
  "started_at": "2026-10-01T12:00:00Z"
}
```

### `listCases` — GET `/experiments/{experiment_id}/cases`

Cases with oracle and per-adapter outcomes.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404), `bad_request` (400)
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "ordinal": 0,
      "origin": "boundary",
      "mr_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "case_seed": 0,
      "oracle_outcome": "ALLOW",
      "results": [
        {
          "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
          "adapter_name": "adapter_name",
          "outcome": "ALLOW",
          "error_kind": "UNSUPPORTED_FEATURE",
          "error_message": "error_message",
          "duration_us": 0,
          "diverges": false,
          "metadata": {}
        }
      ],
      "diverges": false,
      "finding_ids": [
        "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63"
      ],
      "has_witness": false
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `getCase` — GET `/cases/{case_id}`

One case with state, action, oracle trace and all adapter outcomes.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None. The oracle trace is recomputed on read (deterministic).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "ordinal": 0,
  "origin": "boundary",
  "mr_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "parent_case_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "case_seed": 0,
  "state": {},
  "action": {},
  "oracle_outcome": "ALLOW",
  "oracle_trace": {
    "decision": "ALLOW",
    "applicable_rules": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "effect": "permit"
      }
    ],
    "conditions": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "index": 0,
        "value": false
      }
    ]
  },
  "oracle_duration_us": 0,
  "results": [
    {
      "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "adapter_name": "adapter_name",
      "outcome": "ALLOW",
      "error_kind": "UNSUPPORTED_FEATURE",
      "error_message": "error_message",
      "duration_us": 0,
      "diverges": false,
      "metadata": {}
    }
  ],
  "findings": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "experiment_name": "experiment_name",
      "case_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "ordinal": 0,
      "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "adapter_name": "adapter_name",
      "class": "semantic_divergence",
   
  ... (truncated)
```

### `getComparison` — GET `/experiments/{experiment_id}/comparison`

Agreement counts per adapter against the oracle and per adapter pair.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "adapters": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "name": "transfer-v1"
    }
  ],
  "vs_oracle": [
    {
      "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "agree": 0,
      "diverge": 0,
      "error": 0,
      "total": 0
    }
  ],
  "pairs": [
    {
      "a": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "b": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "agree": 0,
      "diverge": 0,
      "error": 0
    }
  ]
}
```

### `getExperimentMetrics` — GET `/experiments/{experiment_id}/metrics`

Metric rows with state configured / executed / measured / not_measured.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "items": [
    {
      "key": "key",
      "label": "label",
      "value": null,
      "unit": "unit",
      "status": "configured",
      "post_hoc": false,
      "computed_at": "2026-10-01T12:00:00Z",
      "provenance": {
        "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "suite_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "seed": 42,
        "manifest_checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
        "code_revision": "code_revision"
      }
    }
  ]
}
```

### `listReports` — GET `/experiments/{experiment_id}/reports`

Generated reports for an experiment.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "format": "json",
      "content_hash": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
      "size_bytes": 0,
      "created_at": "2026-10-01T12:00:00Z"
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `createReport` — POST `/experiments/{experiment_id}/reports`

Generate a report (json, md or html) from persisted data.

- **Validation:** Experiment must be completed, failed or cancelled.
- **Side effects:** Writes a file under the reports directory and a reports row.
- **Errors:** `validation_error` (422), `not_found` (404), `conflict` (409)
- **Example request body:**

```json
{
  "format": "json"
}
```
- **Example response (201):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "format": "json",
  "content_hash": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "size_bytes": 0,
  "created_at": "2026-10-01T12:00:00Z"
}
```

### `downloadReport` — GET `/reports/{report_id}/download`

Download a generated report file.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)

### `listFindings` — GET `/findings`

List findings across experiments.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `bad_request` (400)
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "experiment_name": "experiment_name",
      "case_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "ordinal": 0,
      "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "adapter_name": "adapter_name",
      "class": "semantic_divergence",
      "direction": "over_permissive",
      "mr_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "oracle_outcome": "ALLOW",
      "adapter_outcome": "ALLOW",
      "reproducibility": "reproduced",
      "has_witness": false,
      "created_at": "2026-10-01T12:00:00Z"
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `getFinding` — GET `/findings/{finding_id}`

Finding with its case, oracle trace and witnesses.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "experiment_name": "experiment_name",
  "case_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "ordinal": 0,
  "adapter_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "adapter_name": "adapter_name",
  "class": "semantic_divergence",
  "direction": "over_permissive",
  "mr_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "oracle_outcome": "ALLOW",
  "adapter_outcome": "ALLOW",
  "reproducibility": "reproduced",
  "has_witness": false,
  "created_at": "2026-10-01T12:00:00Z",
  "case": {
    "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
    "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
    "ordinal": 0,
    "origin": "boundary",
    "mr_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
    "parent_case_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
    "case_seed": 0,
    "state": {},
    "action": {},
    "oracle_outcome": "ALLOW",
    "oracle_trace": {
      "decision": "ALLOW",
      "applicable_rules": [
        {
          "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
          "effect": "permit"
        }
      ],
      "conditions": [
        {
          "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
          "index": 0,
          "value": false
        }
      ]
    },
    "oracle_duration_us": 0,
    "results": [
      {
        "adapter_id": "6f1c2a9e-
  ... (truncated)
```

### `minimizeFinding` — POST `/findings/{finding_id}/minimize`

Run the witness minimizer synchronously within the given budget.

- **Validation:** max_evals 1-20000, max_seconds 1-60; only semantic_divergence findings on non-metamorphic cases can be minimized in this version (409 conflict otherwise).
- **Side effects:** Calls the adapter repeatedly (<= max_evals); inserts a witnesses row.
- **Errors:** `validation_error` (422), `not_found` (404), `conflict` (409), `limit_exceeded` (422), `adapter_unreachable` (502)
- **Example request body:**

```json
{
  "strict_direction": true,
  "policy_shrink": false,
  "max_evals": 2000,
  "max_seconds": 10
}
```
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "finding_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "size_before": 0,
  "size_after": 0,
  "minimality": "one_minimal",
  "reproduction_status": "reproduced",
  "has_policy_reduction": false,
  "created_at": "2026-10-01T12:00:00Z",
  "original": {
    "state": {},
    "action": {}
  },
  "minimized": {
    "state": {},
    "action": {},
    "policy": {}
  },
  "changes": [
    {
      "path": "path",
      "kind": "removed",
      "before": null,
      "after": null
    }
  ],
  "oracle_outcome": "ALLOW",
  "adapter_outcome": "ALLOW",
  "oracle_trace": {
    "decision": "ALLOW",
    "applicable_rules": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "effect": "permit"
      }
    ],
    "conditions": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "index": 0,
        "value": false
      }
    ]
  },
  "size_components": {
    "before": {},
    "after": {}
  },
  "evals_used": 0,
  "wall_ms": 0,
  "config": {}
}
```

### `getWitness` — GET `/witnesses/{witness_id}`

Original and minimized case, field-level changes, oracle trace and reproduction status.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "finding_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "size_before": 0,
  "size_after": 0,
  "minimality": "one_minimal",
  "reproduction_status": "reproduced",
  "has_policy_reduction": false,
  "created_at": "2026-10-01T12:00:00Z",
  "original": {
    "state": {},
    "action": {}
  },
  "minimized": {
    "state": {},
    "action": {},
    "policy": {}
  },
  "changes": [
    {
      "path": "path",
      "kind": "removed",
      "before": null,
      "after": null
    }
  ],
  "oracle_outcome": "ALLOW",
  "adapter_outcome": "ALLOW",
  "oracle_trace": {
    "decision": "ALLOW",
    "applicable_rules": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "effect": "permit"
      }
    ],
    "conditions": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "index": 0,
        "value": false
      }
    ]
  },
  "size_components": {
    "before": {},
    "after": {}
  },
  "evals_used": 0,
  "wall_ms": 0,
  "config": {}
}
```

### `reproduceWitness` — POST `/witnesses/{witness_id}/reproduce`

Re-run the minimized case against the adapter 3 times and record the result.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** Calls the adapter 3 times; updates witnesses.reproduction_status.
- **Errors:** `not_found` (404), `adapter_unreachable` (502)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "finding_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "size_before": 0,
  "size_after": 0,
  "minimality": "one_minimal",
  "reproduction_status": "reproduced",
  "has_policy_reduction": false,
  "created_at": "2026-10-01T12:00:00Z",
  "original": {
    "state": {},
    "action": {}
  },
  "minimized": {
    "state": {},
    "action": {},
    "policy": {}
  },
  "changes": [
    {
      "path": "path",
      "kind": "removed",
      "before": null,
      "after": null
    }
  ],
  "oracle_outcome": "ALLOW",
  "adapter_outcome": "ALLOW",
  "oracle_trace": {
    "decision": "ALLOW",
    "applicable_rules": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "effect": "permit"
      }
    ],
    "conditions": [
      {
        "rule_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "index": 0,
        "value": false
      }
    ]
  },
  "size_components": {
    "before": {},
    "after": {}
  },
  "evals_used": 0,
  "wall_ms": 0,
  "config": {}
}
```

### `runBenchmark` — POST `/benchmarks/run`

Run the frozen benchmark manifest in the single worker.

- **Validation:** Manifest hash must match benchmarks/MANIFEST.sha256 unless post_hoc=true (results then flagged post_hoc). 409 if a worker job is active.
- **Side effects:** Starts background execution; writes benchmark_suites, benchmark_trials, experiments, metrics.
- **Errors:** `benchmark_manifest_mismatch` (409), `conflict` (409)
- **Example request body:**

```json
{
  "post_hoc": false
}
```
- **Example response (202):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "status": "queued",
  "manifest_checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "post_hoc": false,
  "done": 0,
  "total": 0,
  "error": "error",
  "created_at": "2026-10-01T12:00:00Z",
  "completed_at": "2026-10-01T12:00:00Z"
}
```

### `listBenchmarkSuites` — GET `/benchmarks/suites`

Benchmark suite runs.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** none beyond the common `host_not_allowed` and `internal_error`
- **Example response (200):**

```json
{
  "items": [
    {
      "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "status": "queued",
      "manifest_checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
      "post_hoc": false,
      "done": 0,
      "total": 0,
      "error": "error",
      "created_at": "2026-10-01T12:00:00Z",
      "completed_at": "2026-10-01T12:00:00Z"
    }
  ],
  "next_cursor": "next_cursor"
}
```

### `getBenchmarkSuite` — GET `/benchmarks/suites/{suite_id}`

Suite status, tier metrics with confidence intervals, per-fault table and false-divergence counts.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** None (read-only).
- **Errors:** `not_found` (404)
- **Example response (200):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "status": "queued",
  "manifest_checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "post_hoc": false,
  "done": 0,
  "total": 0,
  "error": "error",
  "created_at": "2026-10-01T12:00:00Z",
  "completed_at": "2026-10-01T12:00:00Z",
  "metrics": [
    {
      "key": "key",
      "label": "label",
      "value": null,
      "unit": "unit",
      "status": "configured",
      "post_hoc": false,
      "computed_at": "2026-10-01T12:00:00Z",
      "provenance": {
        "experiment_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "suite_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
        "seed": 42,
        "manifest_checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
        "code_revision": "code_revision"
      }
    }
  ],
  "tiers": [
    {
      "tier": "tier",
      "strategy": "random",
      "budget": 1,
      "mean_detection": 0.5,
      "ci_low": 0.5,
      "ci_high": 0.5
    }
  ],
  "per_fault": [
    {
      "fault_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "tier": "tier",
      "policy_id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
      "feature_tags": [
        "feature_tags"
      ],
      "strategy": "random",
      "budget": 1,
      "detected_seeds": 0,
      "seeds": 0,
      "median_cases_to_first_divergence": 0.5
    }
  ],
  "false_divergenc
  ... (truncated)
```

### `cancelBenchmark` — POST `/benchmarks/suites/{suite_id}/cancel`

Cooperative cancel of a running suite.

- **Validation:** Path ids must be UUIDs.
- **Side effects:** Sets a cancel flag.
- **Errors:** `not_found` (404), `conflict` (409)
- **Example response (202):**

```json
{
  "id": "6f1c2a9e-5b7d-4c3e-9a41-0d8e7b2f1a63",
  "status": "queued",
  "manifest_checksum": "9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c9f2c",
  "post_hoc": false,
  "done": 0,
  "total": 0,
  "error": "error",
  "created_at": "2026-10-01T12:00:00Z",
  "completed_at": "2026-10-01T12:00:00Z"
}
```
