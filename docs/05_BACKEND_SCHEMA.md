# AXIOM Backend Schema (NORMATIVE)

SQLite, foreign keys on, WAL, `busy_timeout=5000`. IDs are UUIDv4 text. Timestamps are UTC ISO-8601 text. JSON columns hold JSON text with `CHECK (json_valid(col))`. Enum columns use `CHECK ... IN (...)` with exactly the values in `09_API_CONTRACT.md` (Enumerations). **No secrets are stored** (adapter authentication is the *name* of an environment variable). One numbered migration per schema change; a test builds the database from migrations and compares it to this document.

Tables exist only because an API operation or UI screen reads or writes them. `schema_migrations(version, applied_at)` is infrastructure. There is no table for provider status (derived from the environment) and no import table.

For every table: **Purpose**, **Lifecycle**, columns with constraints, relationships, indexes. The `DB source` column of `FRONTEND_BACKEND_ALIGNMENT.md` names these tables.

## policies
Purpose: named container for versions. Lifecycle: created by `createPolicy`; renamed by `updatePolicy`; deleted by `deletePolicy` only when no experiment references any of its versions.
`id PK`, `name TEXT NOT NULL UNIQUE COLLATE NOCASE (1–128)`, `description TEXT NOT NULL DEFAULT ''`, `created_at`, `updated_at`.

## policy_versions
Purpose: immutable canonical IR snapshots. Lifecycle: inserted by `createPolicyVersion` (idempotent on checksum); never updated; deleted only with the policy.
`id PK`, `policy_id FK→policies ON DELETE CASCADE`, `version INT NOT NULL`, `ir_json TEXT NOT NULL` (canonical form per `IR_SPEC.md` §9), `ir_version TEXT`, `checksum CHAR(64) NOT NULL`, `rule_count INT`, `ops_used_json`, `note TEXT NULL`, `created_at`. `UNIQUE(policy_id, version)`, `UNIQUE(policy_id, checksum)`. Index on `checksum`.

## adapters
Purpose: registry of implementations that can be run (built-in reference, seeded-fault and equivalent variants, external). Lifecycle: built-ins seeded at first start and not deletable; external adapters registered by `registerAdapter`, toggled by `updateAdapter`, health refreshed by `checkAdapter`, deleted by `deleteAdapter` when unreferenced.
`id PK`, `name`, `version`, `kind ∈ builtin|process|http`, `category ∈ reference|seeded_fault|equivalent_variant|external`, `enabled BOOL`, `description`, `config_json` (endpoint / argv / working_dir / auth_env_var name / timeout_ms), `manifest_json NULL`, `health ∈ unknown|healthy|degraded|unreachable DEFAULT 'unknown'`, `last_check_at NULL`, `last_check_json NULL`, `created_at`. `UNIQUE(name, version)`. Index on `(kind, enabled)`.

## experiments
Purpose: one configured run and its progress. Lifecycle: `queued` (create) → `running` (run) → `completed | failed | cancelled`; `interrupted` runs found at startup become `failed` with `error='interrupted'`. Deleted by `deleteExperiment` (cascade).
`id PK`, `name`, `policy_version_id FK→policy_versions ON DELETE RESTRICT`, `strategy ∈ random|boundary|boundary_mr`, `seed INT`, `case_budget INT`, `config_json` (full request incl. generation, minimization, timeouts), `config_checksum`, `status`, `phase NULL ∈ generating|evaluating|minimizing|finalizing`, `done_cases INT DEFAULT 0`, `divergence_count INT DEFAULT 0`, `adapter_error_count INT DEFAULT 0` (progress counters, updated every 50 cases and at the end), `partial BOOL DEFAULT 0`, `cancel_requested BOOL DEFAULT 0`, `error NULL`, `axiom_version`, `code_revision`, `protocol_version`, `ack_external_side_effects BOOL`, `reproduces_experiment_id FK→experiments NULL ON DELETE SET NULL`, `created_at`, `started_at NULL`, `completed_at NULL`. Indexes: `(status)`, `(policy_version_id)`, `(created_at)`.

## experiment_adapters
Purpose: which adapters took part, with the exact adapter state at run time. Lifecycle: inserted at creation; `snapshot_json` refreshed when the run starts (name, version, manifest, config minus secrets) so results stay interpretable if the adapter changes later.
`experiment_id FK ON DELETE CASCADE`, `adapter_id FK ON DELETE RESTRICT`, `snapshot_json`, `PRIMARY KEY(experiment_id, adapter_id)`.

## experiment_cases
Purpose: every evaluated case with the oracle's decision (the evidence). Lifecycle: inserted during a run (or at creation for supplied scenarios); immutable.
`id PK`, `experiment_id FK ON DELETE CASCADE`, `ordinal INT`, `case_seed INT`, `origin ∈ boundary|random|metamorphic|supplied`, `mr_id NULL`, `parent_case_id FK→experiment_cases NULL`, `state_json`, `action_json`, `oracle_outcome ∈ ALLOW|DENY`, `oracle_duration_us INT`, `created_at`. `UNIQUE(experiment_id, ordinal)`. Index `(experiment_id, oracle_outcome)`.

## adapter_results
Purpose: each adapter's response to each case. Lifecycle: inserted during a run; immutable.
`id PK`, `case_id FK ON DELETE CASCADE`, `adapter_id FK`, `outcome ∈ ALLOW|DENY|ERROR`, `error_kind NULL ∈ UNSUPPORTED_FEATURE|INVALID_INPUT|INTERNAL|TRANSPORT|PROTOCOL`, `error_message NULL (≤500)`, `duration_us INT`, `metadata_json NULL (≤2 KiB)`. `UNIQUE(case_id, adapter_id)`. Index `(adapter_id, outcome)`.

## findings
Purpose: an interesting fact about one adapter on one case. Lifecycle: created by the differential engine during a run; `reproducibility` updated by re-runs; deleted with the experiment.
`id PK`, `experiment_id FK ON DELETE CASCADE`, `case_id FK ON DELETE CASCADE`, `adapter_id FK`, `class ∈ semantic_divergence|metamorphic_violation|adapter_error|oracle_inconsistency`, `direction NULL ∈ over_permissive|over_restrictive` (only for `semantic_divergence`: adapter ALLOW/oracle DENY and the reverse), `mr_id NULL`, `related_case_id FK NULL` (the paired case of a metamorphic violation), `reproducibility ∈ reproduced|flaky|not_reproduced|not_checked DEFAULT 'not_checked'`, `created_at`. `UNIQUE(case_id, adapter_id, class)`. Indexes `(experiment_id, class)`, `(adapter_id)`. Oracle and adapter outcomes shown in lists are joined from `experiment_cases` and `adapter_results`.

## witnesses
Purpose: minimized, reproducible form of a finding. Lifecycle: inserted by `minimizeFinding` (one per distinct minimizer config); `reproduction_status` updated by `reproduceWitness`; deleted with the finding.
`id PK`, `finding_id FK ON DELETE CASCADE`, `original_case_id FK`, `minimized_state_json`, `minimized_action_json`, `minimized_policy_json NULL`, `changes_json` (field-level diff), `oracle_outcome`, `adapter_outcome`, `config_json`, `size_before INT`, `size_after INT`, `size_components_json`, `evals_used INT`, `wall_ms INT`, `minimality ∈ one_minimal|budget_exhausted|minimal_in_searched_space`, `reproduction_status ∈ reproduced|flaky|not_reproduced|not_checked`, `created_at`. `UNIQUE(finding_id, config_json)`.

## experiment_metrics
Purpose: persisted metric rows with an explicit state so the UI never shows an unmeasured number. Lifecycle: `configured` at creation, `executed` when the run finishes, `measured` once computed, `not_measured` when it cannot be (for example zero cases).
`id PK`, `experiment_id FK NULL ON DELETE CASCADE`, `suite_id FK NULL ON DELETE CASCADE`, `key`, `label`, `value_json`, `unit NULL`, `status`, `post_hoc BOOL DEFAULT 0`, `computed_at NULL`, `provenance_json`. `CHECK (experiment_id IS NOT NULL OR suite_id IS NOT NULL)`. Index `(experiment_id)`, `(suite_id)`.

## reports
Purpose: generated report files. Lifecycle: inserted by `createReport`; file under the reports directory (server-generated name); row and file deleted with the experiment.
`id PK`, `experiment_id FK ON DELETE CASCADE`, `format ∈ json|md|html`, `content_hash`, `size_bytes`, `relative_path`, `created_at`.

## benchmark_suites
Purpose: one execution of the frozen benchmark manifest. Lifecycle: `queued → running → completed | failed | cancelled`.
`id PK`, `status`, `manifest_checksum`, `post_hoc BOOL`, `done INT`, `total INT`, `error NULL`, `cancel_requested BOOL`, `created_at`, `completed_at NULL`.

## benchmark_trials
Purpose: one (subject, strategy, budget, seed) trial inside a suite; source of every benchmark statistic. Lifecycle: inserted as the suite runs; immutable.
`id PK`, `suite_id FK ON DELETE CASCADE`, `experiment_id FK NULL ON DELETE SET NULL`, `subject_id` (fault or variant id), `subject_kind ∈ fault|equivalent`, `tier`, `policy_id`, `feature_tags_json`, `strategy`, `budget INT`, `seed INT`, `first_divergence_case INT NULL`, `first_divergence_ms INT NULL`, `status ∈ detected|not_detected|adapter_error`. Index `(suite_id, subject_id, strategy, budget)`.

## Implementation notes
* `findings.class = 'oracle_inconsistency'` is reserved: an oracle that violates a metamorphic relation aborts the experiment with status `failed` and an explicit error, because that is a specification or oracle defect, not a finding about an adapter.
* `experiment_cases.origin = 'supplied'` covers scenarios given in the experiment request, including validated Groq suggestions.
* The migration is `backend/axiom/db/migrations/0001_init.sql`; a test compares the enum values in the contract with the CHECK constraints.

## Other rules
* Preserve raw evidence: cases, outcomes and metadata are stored as sent and received.
* Reproduce from configuration: `config_json` + `seed` + `policy_versions.checksum` + `code_revision` + `benchmark_suites.manifest_checksum` are sufficient to re-run.
* Case cap per experiment 100,000; storage estimate is shown in the Experiment Builder before creation.
* Deleting an experiment removes its report files; no automatic retention policy.
