import { ReactElement } from 'react';
import { render } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import App from '../src/App';
import { api } from '../src/api/client';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

export function renderApp(path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 0 } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></QueryClientProvider>);
}
export function renderEl(el: ReactElement, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}>{el}</MemoryRouter></QueryClientProvider>);
}
export const policyIr = (id: string) => JSON.parse(readFileSync(resolve(__dirname, `../../examples/policies/${id}.json`), 'utf-8'));

/** Seeds real data through the real API: a transfer policy, a faulty adapter run with minimization. Returns ids. */
export async function seedDivergence() {
  const p = await api.createPolicy({ name: `transfer-${Math.random().toString(36).slice(2, 8)}`, description: 'e2e' });
  const v = await api.createPolicyVersion(p.id, { ir: policyIr('transfer-v1') });
  const adapters = (await api.listAdapters({ limit: 500 })).items;
  const pick = (n: string) => adapters.find((a) => a.name === n)!.id;
  const e = await api.createExperiment({ name: 'e2e seeded fault', policy_version_id: v.id, adapter_ids: [pick('ref_vm'), pick('ref_sql'), pick('fault.transfer.T1.02')], strategy: 'boundary', seed: 4, case_budget: 400,
    minimization: { enabled: true, strict_direction: true, policy_shrink: false, max_evals: 2000, max_seconds: 10 } });
  await api.runExperiment(e.id);
  for (let i = 0; i < 300; i++) { const pr = await api.getProgress(e.id); if (['completed', 'failed', 'cancelled'].includes(pr.status)) break; await new Promise((r) => setTimeout(r, 200)); }
  return { policy: p, version: v, experiment: e };
}
