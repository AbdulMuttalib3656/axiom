// One-click sample: the transfer policy against two correct implementations and one seeded bug
// ("recipient verification dropped"), 1,000 boundary cases with witness minimization. Uses only the public API.
import { api } from './api/client';
import { copy } from './copy';
import { exampleById } from './examples';

export const SAMPLE = { policy: 'transfer-v1', adapters: ['ref_vm', 'ref_sql', copy.sample.faulty], cases: 1000, seed: 1 } as const;

export async function startSample(onStep: (i: number) => void): Promise<string> {
  const ex = exampleById(SAMPLE.policy)!;
  onStep(0);
  const found = (await api.listPolicies({ q: copy.sample.policyName, limit: 50 })).items.find((p) => p.name === copy.sample.policyName);
  const policy = found ?? await api.createPolicy({ name: copy.sample.policyName, description: `${ex.title}. ${ex.summary}` });
  const latest = (await api.listPolicyVersions(policy.id, { sort: 'version:desc', limit: 1 })).items[0];
  const version = latest ?? await api.createPolicyVersion(policy.id, { ir: ex.ir, note: 'sample' });
  onStep(1);
  const all = (await api.listAdapters({ limit: 500 })).items;
  const ids = SAMPLE.adapters.map((n) => { const a = all.find((x) => x.name === n); if (!a) throw new Error(`built-in adapter ${n} is missing`); return a.id; });
  onStep(2);
  const e = await api.createExperiment({
    name: 'Sample: funds transfer vs. a buggy copy', policy_version_id: version.id, adapter_ids: ids, strategy: 'boundary', seed: SAMPLE.seed, case_budget: SAMPLE.cases,
    minimization: { enabled: true, strict_direction: true, policy_shrink: false, max_evals: 2000, max_seconds: 10 },
  });
  await api.runExperiment(e.id);
  return e.id;
}
