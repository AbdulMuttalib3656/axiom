import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { renderApp, seedDivergence } from './helpers';
import { api } from '../src/api/client';

const wait = { timeout: 30000 };

test('Overview on a fresh database shows real empty states, not sample data', async () => {
  renderApp('/');
  expect((await screen.findAllByText('No experiments have been run yet.', {}, wait)).length).toBeGreaterThan(0);
  expect(screen.getAllByText('No findings.').length).toBeGreaterThan(0);
  expect(screen.getByText(/No external adapters registered\./)).toBeInTheDocument();
  expect(screen.queryByText(/%/)).toBeNull();
});

test('Settings reports the Groq key as not configured and shows runtime values from the API', async () => {
  renderApp('/settings');
  expect(await screen.findByText('Not configured. Core features do not need it.', {}, wait)).toBeInTheDocument();
  expect(await screen.findByText('axiom-adapter/1')).toBeInTheDocument();
  expect(screen.queryByText(/Draft from description/)).toBeNull();
});

test('Adapters page lists the built-in reference implementations from the backend', async () => {
  renderApp('/adapters');
  expect(await screen.findByText('ref_vm', {}, wait)).toBeInTheDocument();
  expect(screen.getByText('ref_sql')).toBeInTheDocument();
  fireEvent.click(screen.getByText('ref_vm'));
  expect(await screen.findByText('Capabilities (manifest)')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Test connection' }));
  expect(await screen.findByText('88 of 88 vectors', {}, wait)).toBeInTheDocument();
});

test('Policy workspace: create a policy, validate the IR live, save a version', async () => {
  renderApp('/policies');
  fireEvent.click(await screen.findByRole('button', { name: 'New policy' }));
  const name = `e2e-${Date.now()}`;
  fireEvent.change(await screen.findByLabelText('Name'), { target: { value: name } });
  fireEvent.click(screen.getByRole('button', { name: 'Create' }));
  expect(await screen.findByText(/No versions yet/, {}, wait)).toBeInTheDocument();
  expect(await screen.findByText(/^Valid\. 1 rules, checksum/, {}, wait)).toBeInTheDocument();
  // break the IR: the error list shows a path
  const editor = screen.getByLabelText('Policy IR (JSON)') as HTMLTextAreaElement;
  const broken = JSON.parse(editor.value); broken.rules[0].conditions[1].args[1] = { op: 'const', name: 'missing' };
  fireEvent.change(editor, { target: { value: JSON.stringify(broken) } });
  expect(await screen.findByText(/is not defined/, {}, wait)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Save as new version' })).toBeDisabled();
  fireEvent.change(editor, { target: { value: JSON.stringify({ ...broken, rules: [{ ...broken.rules[0], conditions: [broken.rules[0].conditions[0]] }] }) } });
  const save = screen.getByRole('button', { name: 'Save as new version' });
  await waitFor(() => expect(save).toBeEnabled(), wait);
  fireEvent.click(save);
  expect(await screen.findByText(/Version 1/, {}, wait)).toBeInTheDocument();
  expect(await screen.findByRole('heading', { name: 'Evaluate case' })).toBeInTheDocument();
});

test('Seeded fault: Results show the differing case, the case panel shows the oracle trace; Witnesses minimize and reproduce', async () => {
  const { experiment } = await seedDivergence();
  const done = await api.getExperiment(experiment.id); expect(done.status).toBe('completed'); expect(done.counts.divergences).toBeGreaterThan(0);
  renderApp(`/results?experiment=${experiment.id}`);
  const checkbox = await screen.findByLabelText('Differing only', {}, wait); fireEvent.click(checkbox);
  const row = (await screen.findAllByText('fault.transfer.T1.02', { selector: 'th' }, wait))[0]; expect(row).toBeInTheDocument();
  await waitFor(() => expect(screen.getAllByRole('row').length).toBeGreaterThan(1), wait);
  fireEvent.click(screen.getAllByRole('row')[1]);
  expect(await screen.findByText('Oracle trace', {}, wait)).toBeInTheDocument();
  fireEvent.keyDown(window, { key: 'Escape' });
  fireEvent.click(screen.getByRole('tab', { name: 'Findings' }));
  const findingRows = await screen.findAllByText('Decision differs from oracle', {}, wait); expect(findingRows.length).toBeGreaterThan(0);
  expect(screen.getAllByText('Adapter denies, oracle allows').length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole('tab', { name: 'Metrics' }));
  expect(await screen.findByText('Cases evaluated', {}, wait)).toBeInTheDocument();
});

test('Witness Explorer shows original versus minimized case and a reproduced status from the backend', async () => {
  const { experiment } = await seedDivergence();
  const findings = await api.listFindings({ experiment_id: experiment.id, has_witness: true }); expect(findings.items.length).toBeGreaterThan(0);
  const f = findings.items[0]; const detail = await api.getFinding(f.id);
  renderApp(`/witnesses?finding=${f.id}&witness=${detail.witnesses[0].id}`);
  expect(await screen.findByText('Original', {}, wait)).toBeInTheDocument(); expect(screen.getByText('Minimized')).toBeInTheDocument(); expect(screen.getByText('Changes')).toBeInTheDocument();
  expect(await screen.findByText('1-minimal', {}, wait)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Reproduce' }));
  await waitFor(() => expect(screen.getAllByText('Reproduced (3/3)').length).toBeGreaterThan(0), wait);
});

test('Comparison matrix lists agreement counts per adapter and drills down to cases', async () => {
  const { experiment } = await seedDivergence();
  renderApp(`/comparison?experiment=${experiment.id}`);
  expect(await screen.findByText('Agreement matrix', {}, wait)).toBeInTheDocument();
  const cells = await screen.findAllByText(/agree · \d+ differ · \d+ error/, {}, wait); expect(cells.length).toBeGreaterThan(3);
  fireEvent.click(cells.find((c) => /[1-9]\d* differ/.test(c.textContent ?? ''))!);
  expect(await screen.findByText(/Differing cases:/, {}, wait)).toBeInTheDocument();
});

test('Experiment run page shows persisted progress, never simulated', async () => {
  const { experiment } = await seedDivergence();
  renderApp(`/experiments/${experiment.id}`);
  expect(await screen.findByText('Cases 400 of 400', {}, wait)).toBeInTheDocument();
  const bar = screen.getByRole('progressbar'); expect(bar).toHaveAttribute('aria-valuenow', '100');
  expect(screen.getAllByText('Completed').some((el) => el.classList.contains('chip'))).toBe(true);   // the status chip, not the static row label
});

test('Experiment builder creates a real experiment and runs it', async () => {
  const p = await api.createPolicy({ name: `builder-${Date.now()}` }); await api.createPolicyVersion(p.id, { ir: (await import('./helpers')).policyIr('read-small-v1') });
  renderApp('/experiments/new');
  const policySel = await screen.findByLabelText('Policy', {}, wait) as HTMLSelectElement;
  await waitFor(() => expect(Array.from(policySel.options).some((o) => o.text.startsWith('builder-'))).toBe(true), wait);
  fireEvent.change(policySel, { target: { value: Array.from(policySel.options).find((o) => o.text === p.name)!.value } });
  await waitFor(() => expect((screen.getByLabelText('Version') as HTMLSelectElement).options.length).toBeGreaterThan(0), wait);
  fireEvent.click(await screen.findByLabelText(/^ref_vm/, {}, wait)); fireEvent.click(screen.getByLabelText(/^ref_sql/));
  fireEvent.change(screen.getByLabelText(/^Number of cases/), { target: { value: '120' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create and run' }));
  expect(await screen.findByText(/Cases \d+ of 120/, {}, wait)).toBeInTheDocument();
  // "Completed" is also a static row label in the configuration panel, so wait for the Reproduce button instead:
  // it is rendered only once the run has actually completed.
  expect(await screen.findByRole('button', { name: 'Reproduce' }, wait)).toBeInTheDocument();
  const list = await api.listExperiments({ sort: 'created_at:desc', limit: 1 }); expect(list.items[0].counts.cases).toBe(120);
});

test('Untrusted strings are rendered as text, never as markup', async () => {
  const name = '<img src=x onerror="window.__xss=1"><b>bold</b>';
  const p = await api.createPolicy({ name, description: '<script>window.__xss=1</script>' });
  const { container } = renderApp(`/policies?policy=${p.id}`);
  expect((await screen.findAllByText(name, {}, wait)).length).toBeGreaterThan(0);
  expect(container.querySelector('img')).toBeNull(); expect(container.querySelector('script')).toBeNull(); expect(container.querySelector('b')).toBeNull();
  expect((window as unknown as { __xss?: number }).__xss).toBeUndefined();
});
