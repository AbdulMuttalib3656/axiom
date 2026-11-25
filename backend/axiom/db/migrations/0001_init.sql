CREATE TABLE policies(
  id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK(length(name) BETWEEN 1 AND 128),
  description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE policy_versions(
  id TEXT PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES policies(id) ON DELETE CASCADE, version INTEGER NOT NULL,
  ir_json TEXT NOT NULL CHECK(json_valid(ir_json)), ir_version TEXT NOT NULL, checksum TEXT NOT NULL, rule_count INTEGER NOT NULL,
  ops_used_json TEXT NOT NULL CHECK(json_valid(ops_used_json)), note TEXT, created_at TEXT NOT NULL,
  UNIQUE(policy_id, version), UNIQUE(policy_id, checksum));
CREATE INDEX ix_pv_checksum ON policy_versions(checksum);
CREATE TABLE adapters(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN('builtin','process','http')),
  category TEXT NOT NULL CHECK(category IN('reference','seeded_fault','equivalent_variant','external')), enabled INTEGER NOT NULL DEFAULT 1,
  description TEXT NOT NULL DEFAULT '', config_json TEXT NOT NULL CHECK(json_valid(config_json)), manifest_json TEXT CHECK(manifest_json IS NULL OR json_valid(manifest_json)),
  health TEXT NOT NULL DEFAULT 'unknown' CHECK(health IN('unknown','healthy','degraded','unreachable')),
  last_check_at TEXT, last_check_json TEXT, created_at TEXT NOT NULL, UNIQUE(name, version));
CREATE INDEX ix_adapters_kind ON adapters(kind, enabled);
CREATE TABLE experiments(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, policy_version_id TEXT NOT NULL REFERENCES policy_versions(id) ON DELETE RESTRICT,
  strategy TEXT NOT NULL CHECK(strategy IN('random','boundary','boundary_mr')), seed INTEGER NOT NULL, case_budget INTEGER NOT NULL,
  config_json TEXT NOT NULL CHECK(json_valid(config_json)), config_checksum TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN('queued','running','completed','failed','cancelled')),
  phase TEXT CHECK(phase IS NULL OR phase IN('generating','evaluating','minimizing','finalizing')),
  done_cases INTEGER NOT NULL DEFAULT 0, divergence_count INTEGER NOT NULL DEFAULT 0, adapter_error_count INTEGER NOT NULL DEFAULT 0,
  partial INTEGER NOT NULL DEFAULT 0, cancel_requested INTEGER NOT NULL DEFAULT 0, error TEXT, axiom_version TEXT NOT NULL, code_revision TEXT NOT NULL,
  protocol_version TEXT NOT NULL, ack_external_side_effects INTEGER NOT NULL DEFAULT 0,
  reproduces_experiment_id TEXT REFERENCES experiments(id) ON DELETE SET NULL, created_at TEXT NOT NULL, started_at TEXT, completed_at TEXT);
CREATE INDEX ix_exp_status ON experiments(status);
CREATE INDEX ix_exp_pv ON experiments(policy_version_id);
CREATE INDEX ix_exp_created ON experiments(created_at);
CREATE TABLE experiment_adapters(
  experiment_id TEXT NOT NULL REFERENCES experiments(id) ON DELETE CASCADE, adapter_id TEXT NOT NULL REFERENCES adapters(id) ON DELETE RESTRICT,
  snapshot_json TEXT CHECK(snapshot_json IS NULL OR json_valid(snapshot_json)), PRIMARY KEY(experiment_id, adapter_id));
CREATE TABLE experiment_cases(
  id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL REFERENCES experiments(id) ON DELETE CASCADE, ordinal INTEGER NOT NULL, case_seed INTEGER NOT NULL,
  origin TEXT NOT NULL CHECK(origin IN('boundary','random','metamorphic','supplied')), mr_id TEXT, parent_case_id TEXT REFERENCES experiment_cases(id),
  state_json TEXT NOT NULL CHECK(json_valid(state_json)), action_json TEXT NOT NULL CHECK(json_valid(action_json)),
  oracle_outcome TEXT NOT NULL CHECK(oracle_outcome IN('ALLOW','DENY')), oracle_duration_us INTEGER NOT NULL, created_at TEXT NOT NULL,
  UNIQUE(experiment_id, ordinal));
CREATE INDEX ix_cases_exp_outcome ON experiment_cases(experiment_id, oracle_outcome);
CREATE TABLE adapter_results(
  id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES experiment_cases(id) ON DELETE CASCADE, adapter_id TEXT NOT NULL REFERENCES adapters(id),
  outcome TEXT NOT NULL CHECK(outcome IN('ALLOW','DENY','ERROR')),
  error_kind TEXT CHECK(error_kind IS NULL OR error_kind IN('UNSUPPORTED_FEATURE','INVALID_INPUT','INTERNAL','TRANSPORT','PROTOCOL')),
  error_message TEXT, duration_us INTEGER NOT NULL, metadata_json TEXT CHECK(metadata_json IS NULL OR json_valid(metadata_json)), UNIQUE(case_id, adapter_id));
CREATE INDEX ix_results_adapter ON adapter_results(adapter_id, outcome);
CREATE TABLE findings(
  id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL REFERENCES experiments(id) ON DELETE CASCADE, case_id TEXT NOT NULL REFERENCES experiment_cases(id) ON DELETE CASCADE,
  adapter_id TEXT NOT NULL REFERENCES adapters(id),
  class TEXT NOT NULL CHECK(class IN('semantic_divergence','metamorphic_violation','adapter_error','oracle_inconsistency')),
  direction TEXT CHECK(direction IS NULL OR direction IN('over_permissive','over_restrictive')), mr_id TEXT, related_case_id TEXT REFERENCES experiment_cases(id),
  reproducibility TEXT NOT NULL DEFAULT 'not_checked' CHECK(reproducibility IN('reproduced','flaky','not_reproduced','not_checked')), created_at TEXT NOT NULL,
  UNIQUE(case_id, adapter_id, class));
CREATE INDEX ix_find_exp ON findings(experiment_id, class);
CREATE INDEX ix_find_adapter ON findings(adapter_id);
CREATE TABLE witnesses(
  id TEXT PRIMARY KEY, finding_id TEXT NOT NULL REFERENCES findings(id) ON DELETE CASCADE, original_case_id TEXT NOT NULL REFERENCES experiment_cases(id),
  minimized_state_json TEXT NOT NULL, minimized_action_json TEXT NOT NULL, minimized_policy_json TEXT, changes_json TEXT NOT NULL,
  oracle_outcome TEXT NOT NULL, adapter_outcome TEXT NOT NULL, config_json TEXT NOT NULL, size_before INTEGER NOT NULL, size_after INTEGER NOT NULL,
  size_components_json TEXT NOT NULL, evals_used INTEGER NOT NULL, wall_ms INTEGER NOT NULL,
  minimality TEXT NOT NULL CHECK(minimality IN('one_minimal','budget_exhausted','minimal_in_searched_space')),
  reproduction_status TEXT NOT NULL DEFAULT 'not_checked' CHECK(reproduction_status IN('reproduced','flaky','not_reproduced','not_checked')),
  created_at TEXT NOT NULL, UNIQUE(finding_id, config_json));
CREATE TABLE benchmark_suites(
  id TEXT PRIMARY KEY, status TEXT NOT NULL CHECK(status IN('queued','running','completed','failed','cancelled')), manifest_checksum TEXT NOT NULL,
  post_hoc INTEGER NOT NULL DEFAULT 0, done INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL DEFAULT 0, error TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, completed_at TEXT);
CREATE TABLE benchmark_trials(
  id TEXT PRIMARY KEY, suite_id TEXT NOT NULL REFERENCES benchmark_suites(id) ON DELETE CASCADE, experiment_id TEXT REFERENCES experiments(id) ON DELETE SET NULL,
  subject_id TEXT NOT NULL, subject_kind TEXT NOT NULL CHECK(subject_kind IN('fault','equivalent')), tier TEXT, policy_id TEXT NOT NULL, feature_tags_json TEXT NOT NULL,
  strategy TEXT NOT NULL, budget INTEGER NOT NULL, seed INTEGER NOT NULL, first_divergence_case INTEGER, first_divergence_ms INTEGER,
  status TEXT NOT NULL CHECK(status IN('detected','not_detected','adapter_error')));
CREATE INDEX ix_trials ON benchmark_trials(suite_id, subject_id, strategy, budget);
CREATE TABLE experiment_metrics(
  id TEXT PRIMARY KEY, experiment_id TEXT REFERENCES experiments(id) ON DELETE CASCADE, suite_id TEXT REFERENCES benchmark_suites(id) ON DELETE CASCADE,
  key TEXT NOT NULL, label TEXT NOT NULL, value_json TEXT NOT NULL, unit TEXT,
  status TEXT NOT NULL CHECK(status IN('configured','executed','measured','not_measured')), post_hoc INTEGER NOT NULL DEFAULT 0, computed_at TEXT,
  provenance_json TEXT NOT NULL DEFAULT '{}', CHECK(experiment_id IS NOT NULL OR suite_id IS NOT NULL));
CREATE INDEX ix_metrics_exp ON experiment_metrics(experiment_id);
CREATE INDEX ix_metrics_suite ON experiment_metrics(suite_id);
CREATE TABLE reports(
  id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL REFERENCES experiments(id) ON DELETE CASCADE, format TEXT NOT NULL CHECK(format IN('json','md','html')),
  content_hash TEXT NOT NULL, size_bytes INTEGER NOT NULL, relative_path TEXT NOT NULL, created_at TEXT NOT NULL);
