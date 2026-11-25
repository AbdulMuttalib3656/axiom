import { useEffect, useMemo, useState } from 'react';
import { Link, Route, Routes, useNavigate, useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { Adapter, Experiment, ExperimentCreate, Strategy, SuppliedScenario } from '../api/types';
import { Confirm, DataTable, ErrorBanner, Field, Icon, JsonView, Kv, Loading, Panel, StatusChip, Term } from '../components';
import { copy } from '../copy';
import { useAction, useApi, usePaged, useSort } from '../hooks';
import { fmtMs, fmtTime, pct, pretty } from '../util';
import Page from './Layout';

const FAMILIES = ['numeric', 'aggregate', 'temporal', 'approval', 'ordering', 'binding'] as const;
const RELATIONS = ['MR1', 'MR2', 'MR3', 'MR4', 'MR5', 'MR6', 'MR7', 'MR8'] as const;
const FAMILY_LABEL: Record<string, string> = { numeric: 'Numeric', aggregate: 'Aggregate', temporal: 'Temporal', approval: 'Approval', ordering: 'Ordering', binding: 'Binding' };

export default function Experiments() {
  return <Routes><Route index element={<List />} /><Route path="new" element={<Builder />} /><Route path=":id" element={<Run />} /></Routes>;
}

function List() {
  const nav = useNavigate(); const { sort, toggle } = useSort('created_at:desc'); const [status, setStatus] = useState('');
  const [policy, setPolicy] = useState('');
  const policies = usePaged(['policies-pick'], (cursor) => api.listPolicies({ limit: 100, cursor, sort: 'name:asc' }));
  const list = usePaged(['experiments', sort, status, policy], (cursor) => api.listExperiments({ sort, status: status || undefined, policy_id: policy || undefined, limit: 50, cursor }), true, 3000);
  return (
    <Page title={copy.experiments.title} lede={copy.lede.experiments} actions={<button className="primary" onClick={() => nav('/experiments/new')}>{copy.experiments.builderTitle}</button>}>
      <div className="row">
        <label className="inline">Status <select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All</option>{Object.entries(copy.status).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="inline">Policy <select value={policy} onChange={(e) => setPolicy(e.target.value)}><option value="">All</option>{policies.items.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
      </div>
      <ErrorBanner error={list.error} onRetry={() => list.refetch()} />
      <DataTable rows={list.items} rowKey={(e) => e.id} sort={sort} onSort={toggle} loading={list.loading} more={list.more} onMore={() => list.loadMore()} loadingMore={list.loadingMore} onRow={(e) => nav(`/experiments/${e.id}`)} empty={<>{copy.experiments.noneListed} <Link to="/">Run the sample check</Link> or create a new experiment.</>} cols={[
        { key: 'name', header: 'Name', sort: 'name', render: (e) => e.name }, { key: 'pol', header: 'Policy', render: (e) => `${e.policy_name} v${e.policy_version}` },
        { key: 'st', header: 'Status', sort: 'status', render: (e) => <StatusChip s={e.status} /> }, { key: 'str', header: 'Strategy', render: (e) => copy.strategy[e.strategy] },
        { key: 'seed', header: 'Seed', num: true, render: (e) => e.seed }, { key: 'c', header: 'Cases', num: true, render: (e) => `${e.counts.cases} / ${e.case_budget}` },
        { key: 'd', header: 'Differing', num: true, render: (e) => e.counts.divergences }, { key: 'w', header: 'Witnesses', num: true, render: (e) => e.counts.witnesses },
        { key: 't', header: 'Created', sort: 'created_at', render: (e) => fmtTime(e.created_at) }]} />
    </Page>
  );
}

function Builder() {
  const nav = useNavigate(); const act = useAction();
  const cfg = useApi(['config'], () => api.getConfig()); const prov = useApi(['provider'], () => api.getProviderStatus());
  const policies = usePaged(['policies-pick'], (cursor) => api.listPolicies({ limit: 100, cursor, sort: 'name:asc' }));
  const [policyId, setPolicyId] = useState(''); const [versionId, setVersionId] = useState('');
  const versions = usePaged(['versions', policyId], (cursor) => api.listPolicyVersions(policyId, { limit: 50, cursor, sort: 'version:desc' }), !!policyId);
  const adapters = usePaged(['adapters-enabled'], (cursor) => api.listAdapters({ enabled: true, limit: 200, cursor, sort: 'name:asc' }));
  const [name, setName] = useState(''); const [strategy, setStrategy] = useState<Strategy>('boundary'); const [seed, setSeed] = useState(1); const [budget, setBudget] = useState(1000);
  const [sel, setSel] = useState<string[]>([]); const [fams, setFams] = useState<string[]>([...FAMILIES]); const [rels, setRels] = useState<string[]>([...RELATIONS]);
  const [min, setMin] = useState({ enabled: true, strict_direction: true, policy_shrink: false, max_evals: 2000, max_seconds: 10 });
  const [timeout, setTimeoutMs] = useState(2000); const [ack, setAck] = useState(false); const [cat, setCat] = useState('');
  const [supplied, setSupplied] = useState<SuppliedScenario[]>([]);
  const maxCases = cfg.data?.limits.max_cases ?? 100000; const maxAdapters = cfg.data?.limits.max_adapters ?? 5;

  useEffect(() => { if (!policyId && policies.items.length) setPolicyId(policies.items[0].id); }, [policies.items, policyId]);
  useEffect(() => { setVersionId(versions.items[0]?.id ?? ''); }, [versions.items.length, policyId]);   // eslint-disable-line react-hooks/exhaustive-deps
  const chosen: Adapter[] = adapters.items.filter((a) => sel.includes(a.id));
  const needsAck = chosen.some((a) => a.capabilities?.side_effects === 'external_declared');
  const verDetail = useApi(['version', versionId], () => api.getPolicyVersion(versionId), { enabled: !!versionId });
  const policyKey = (verDetail.data?.ir as { policy_id?: string } | undefined)?.policy_id?.replace(/-v\d+$/, '');   // fault ids drop the version: transfer-v1 -> fault.transfer.*
  // seeded faults are written for one policy; offering the others would only produce a compatibility error
  const shown = adapters.items.filter((a) => (!cat || a.category === cat) && (a.category !== 'seeded_fault' || (!!policyKey && a.name.startsWith(`fault.${policyKey}.`))));
  const estMb = ((budget * (1100 + 220 * Math.max(1, sel.length))) / 1e6).toFixed(1);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const submit = async (run: boolean) => {
    const body: ExperimentCreate = {
      name: name.trim() || `Experiment ${new Date().toISOString().slice(0, 16)}`, policy_version_id: versionId, adapter_ids: sel, strategy, seed, case_budget: budget,
      generation: { boundary_families: strategy === 'random' ? [] : (fams as never[]), metamorphic_relations: strategy === 'boundary_mr' ? (rels as never[]) : [] },
      minimization: min, per_call_timeout_ms: timeout, acknowledge_external_side_effects: ack, supplied_scenarios: supplied,
    };
    setFieldErrors({});
    const e = await act.run(() => api.createExperiment(body), [['experiments'], ['overview']]);
    if (!e) { if (act.error) setFieldErrors(Object.fromEntries(act.error.details.map((d) => [d.path, d.issue]))); return; }
    if (run) { const r = await act.run(() => api.runExperiment(e.id), [['experiments']]); if (!r) { nav(`/experiments/${e.id}`); return; } }
    nav(`/experiments/${e.id}`);
  };
  const suggest = useAction();
  return (
    <Page title={copy.experiments.builderTitle} lede={copy.lede.builder} actions={<Link to="/experiments">Back to experiments</Link>}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); void submit(false); }} style={{ maxWidth: 980 }}>
        <Panel title="1. What to test">
          <div className="cols3">
            <Field label="Name"><input value={name} onChange={(e) => setName(e.target.value)} maxLength={128} placeholder="Optional" /></Field>
            <Field label="Policy"><select value={policyId} onChange={(e) => setPolicyId(e.target.value)} required>{policies.items.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
            <Field label="Version"><select value={versionId} onChange={(e) => setVersionId(e.target.value)} required>{versions.items.map((v) => <option key={v.id} value={v.id}>v{v.version} · {v.checksum.slice(0, 8)}</option>)}</select></Field>
          </div>
          {!policies.items.length && !policies.loading && <div className="hint">{copy.overview.noPolicies} <Link to="/policies?new=1">Create a policy from an example</Link> first.</div>}
        </Panel>
        <Panel title={`2. Implementations to compare (${sel.length} of ${maxAdapters})`} actions={<select aria-label="Category filter" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All kinds</option>{Object.entries(copy.adapters.category).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}>
          <div className="hint" style={{ marginBottom: 8 }}>Every selected implementation is compared with the policy's reference answer. Tip: add <code>ref_vm</code> as a known-good baseline next to the system you are testing.</div>
          {!adapters.items.length && !adapters.loading ? <div className="empty">{copy.experiments.noAdapters}</div> : (
            <div className="list" style={{ maxHeight: 300, overflow: 'auto' }}>{(['external', 'reference', 'seeded_fault', 'equivalent_variant'] as const).filter((c) => shown.some((a) => a.category === c)).map((c) => (
              <div key={c}><div className="cat">{copy.adapters.category[c]}<span>· {copy.categoryHelp[c]}</span></div>
                {shown.filter((a) => a.category === c).map((a) => (
                  <label key={a.id} className="item" style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                    <input type="checkbox" checked={sel.includes(a.id)} disabled={!sel.includes(a.id) && sel.length >= maxAdapters} onChange={(e) => setSel(e.target.checked ? [...sel, a.id] : sel.filter((x) => x !== a.id))} />
                    <span className="grow">{a.name}{a.description && <span className="muted small"> · {a.description.replace(/^\[T\d\] /, '')}</span>}</span></label>))}</div>))}</div>)}
          {needsAck && <label className="inline" style={{ marginTop: 8 }}><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />{copy.experiments.sideEffects}</label>}
        </Panel>
        <Panel title="3. How to generate cases">
          <div className="cols3">
            <Field label="Strategy"><select value={strategy} onChange={(e) => setStrategy(e.target.value as Strategy)}>{Object.entries(copy.strategy).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <Field label="Seed"><input type="number" min={0} max={2147483647} value={seed} onChange={(e) => setSeed(Math.max(0, Math.floor(+e.target.value || 0)))} /></Field>
            <Field label="Number of cases" hint={`At most ${maxCases.toLocaleString()} cases and ${maxAdapters} adapters. Stores about ${estMb} MB.`}><input type="number" min={1} max={maxCases} value={budget} onChange={(e) => setBudget(Math.max(1, Math.floor(+e.target.value || 1)))} /></Field>
          </div>
          <div className="hint">{copy.strategyHelp[strategy]} {copy.experiments.sameHint}</div>
          <div className="row" style={{ marginTop: 6 }}><label className="inline"><input type="checkbox" checked={min.enabled} onChange={(e) => setMin({ ...min, enabled: e.target.checked })} />Minimize witnesses</label>
            <span className="hint">Shrinks every disagreement to the smallest input that still triggers it. Recommended.</span></div>
        </Panel>
        <details className="advanced"><summary>Advanced settings</summary><div className="inner">
          {strategy !== 'random' && <div><h3 style={{ marginTop: 0 }}>Boundary families</h3><div className="row">{FAMILIES.map((f) => <label key={f} className="inline"><input type="checkbox" checked={fams.includes(f)} onChange={(e) => setFams(e.target.checked ? [...fams, f] : fams.filter((x) => x !== f))} />{FAMILY_LABEL[f]}</label>)}</div></div>}
          {strategy === 'boundary_mr' && <div><h3>Metamorphic relations</h3><div className="row">{RELATIONS.map((r) => <label key={r} className="inline"><input type="checkbox" checked={rels.includes(r)} onChange={(e) => setRels(e.target.checked ? [...rels, r] : rels.filter((x) => x !== r))} />{r}</label>)}</div>
            <div className="hint">A relation runs only if its static applicability check passes for the policy; follow-up cases count toward the number of cases.</div></div>}
          <div><h3 style={{ marginTop: 0 }}>Witness minimization</h3>
          <div className="row"><label className="inline"><input type="checkbox" checked={min.strict_direction} disabled={!min.enabled} onChange={(e) => setMin({ ...min, strict_direction: e.target.checked })} />Strict direction</label>
            <label className="inline"><input type="checkbox" checked={min.policy_shrink} disabled={!min.enabled} onChange={(e) => setMin({ ...min, policy_shrink: e.target.checked })} />Reduce policy too</label></div>
          <div className="cols3" style={{ marginTop: 8 }}>
            <Field label="Max evaluations"><input type="number" min={1} max={cfg.data?.limits.minimizer_max_evals ?? 20000} disabled={!min.enabled} value={min.max_evals} onChange={(e) => setMin({ ...min, max_evals: +e.target.value })} /></Field>
            <Field label="Max seconds"><input type="number" min={1} max={cfg.data?.limits.minimizer_max_seconds ?? 60} disabled={!min.enabled} value={min.max_seconds} onChange={(e) => setMin({ ...min, max_seconds: +e.target.value })} /></Field>
            <Field label="Per-call timeout (ms)" hint="How long one implementation may take per case."><input type="number" min={100} max={cfg.data?.limits.adapter_timeout_ms_max ?? 10000} value={timeout} onChange={(e) => setTimeoutMs(+e.target.value)} /></Field>
          </div></div>
        </div></details>
        {prov.data?.groq.configured && (
          <Panel title="Suggested scenarios (Groq)" actions={<button type="button" disabled={suggest.busy || !versionId} onClick={async () => {
            const r = await suggest.run(() => api.suggestScenarios({ policy_version_id: versionId, count: 10 }));
            if (r) setSupplied(r.candidates.filter((c) => c.valid).map((c) => ({ state: c.state, action: c.action, label: 'suggested' })));
          }}>{suggest.busy ? copy.loading : copy.experiments.suggest}</button>}>
            <div className="hint">{copy.groqNote} Valid candidates are added as supplied cases and judged by the oracle like any other case.</div>
            <ErrorBanner error={suggest.error} />{supplied.length > 0 && <div className="row" style={{ marginTop: 6 }}><span>{supplied.length} scenarios added.</span><button type="button" className="link" onClick={() => setSupplied([])}>Clear</button></div>}
          </Panel>)}
        <ErrorBanner error={act.error} />
        {Object.keys(fieldErrors).length > 0 && <div className="err small">{Object.entries(fieldErrors).map(([k, v]) => <div key={k}><code>{k}</code>: {v}</div>)}</div>}
        <div className="row"><button className="primary" type="button" disabled={act.busy || !versionId || !sel.length || (needsAck && !ack)} onClick={() => void submit(true)}>{copy.experiments.createRun}</button>
          <button type="submit" disabled={act.busy || !versionId || !sel.length || (needsAck && !ack)}>{copy.experiments.create}</button>
          {!sel.length && <span className="hint">Select at least one adapter.</span>}</div>
      </form>
    </Page>
  );
}

function Run() {
  const { id } = useParams(); const nav = useNavigate(); const act = useAction(); const [del, setDel] = useState(false);
  const progress = useApi(['progress', id], () => api.getProgress(id!), { poll: (d) => (d && (d.status === 'queued' || d.status === 'running') ? 1000 : false) });
  const exp = useApi(['experiment', id, progress.data?.status], () => api.getExperiment(id!), { keep: true });   // no flash to Loading when the status changes
  const e = exp.data; const p = progress.data;
  if (exp.isLoading) return <Page title="Experiment"><Loading /></Page>;
  if (exp.error) return <Page title="Experiment"><ErrorBanner error={exp.error as Error} onRetry={() => exp.refetch()} /></Page>;
  if (!e || !p) return null;
  const pctDone = p.total ? Math.round((p.done / p.total) * 100) : 0;
  const busyJob = p.status === 'queued' || p.status === 'running';
  return (
    <Page title={e.name} ctx={`${e.policy_name} v${e.policy_version}`} actions={<>
      {p.status === 'queued' && <button className="primary" disabled={act.busy} onClick={() => act.run(() => api.runExperiment(e.id), [['progress', id], ['experiment', id]])}>{copy.experiments.start}</button>}
      {busyJob && <button disabled={act.busy} onClick={() => act.run(() => api.cancelExperiment(e.id), [['progress', id], ['experiment', id]])}>{copy.experiments.cancel}</button>}
      {p.status === 'completed' && <button disabled={act.busy} onClick={async () => { const r = await act.run(() => api.reproduceExperiment(e.id), [['experiments']]); if (r) nav(`/experiments/${r.id}`); }}>{copy.experiments.reproduce}</button>}
      <button className="danger" disabled={p.status === 'running'} onClick={() => setDel(true)}>{copy.experiments.del}</button></>}>
      <ErrorBanner error={act.error} />
      {del && <Confirm title={copy.experiments.del} confirmLabel="Delete" body={`Delete ${e.name} and its ${p.done} cases, findings, witnesses, reports and metrics? This cannot be undone.`} onCancel={() => setDel(false)}
        onConfirm={async () => { setDel(false); const r = await act.run(async () => { await api.deleteExperiment(e.id); return true; }, [['experiments'], ['overview']]); if (r) nav('/experiments'); }} />}
      <Panel title="Progress">
        <div className="row" style={{ marginBottom: 8 }}><StatusChip s={p.status} />{p.phase && <span className="muted">{copy.phase[p.phase]}</span>}{e.partial && <span className="chip diverge">Partial</span>}<span className="grow" />
          <span className="muted">Elapsed {fmtMs(p.elapsed_ms)}</span></div>
        <div className="progress" role="progressbar" aria-valuenow={pctDone} aria-valuemin={0} aria-valuemax={100} aria-label="Cases evaluated"><div style={{ width: `${pctDone}%` }} /></div>
        <div className="row" style={{ marginTop: 8 }}><span>Cases {p.done.toLocaleString()} of {p.total.toLocaleString()}</span><span>Differing {p.divergences}</span><span>Adapter errors {p.adapter_errors}</span></div>
        {p.status === 'failed' && <div className="banner" style={{ marginTop: 8 }}>{e.error === 'interrupted' ? copy.experiments.interrupted : copy.experiments.failed(e.error ?? 'unknown error')}</div>}
        {e.error && p.status !== 'failed' && <div className="banner warn" style={{ marginTop: 8 }}>{e.error}</div>}
        {p.status === 'completed' && e.counts.divergences === 0 && <div className="hint" style={{ marginTop: 8 }}>{copy.results.noDiff(e.counts.cases)}</div>}
        {e.reproduction && <div className="hint" style={{ marginTop: 8 }}>{e.reproduction.identical === null ? 'Reproduction pending.' : e.reproduction.identical ? 'Reproduction: results identical to the original.' : `Reproduction: ${e.reproduction.differing_cases} cases differ from the original.`}</div>}
      </Panel>
      {p.status === 'completed' && <RunVerdict e={e} />}
      <div className="cols2">
        <Panel title="Configuration"><Kv rows={[['Strategy', copy.strategy[e.strategy]], ['Seed', e.seed], ['Case budget', e.case_budget.toLocaleString()], ['Policy checksum', <code key="c">{e.checksum}</code>],
          ['AXIOM / code revision', `${e.axiom_version} / ${e.code_revision}`], ['Created', fmtTime(e.created_at)], ['Started', fmtTime(e.started_at)], ['Completed', fmtTime(e.completed_at)],
          ['Reproduces', e.reproduces_experiment_id ? <Link key="r" to={`/experiments/${e.reproduces_experiment_id}`}>original</Link> : '—']]} /></Panel>
        <Panel title="Implementations"><DataTable rows={e.adapters} rowKey={(a) => a.id} cols={[{ key: 'n', header: 'Name', render: (a) => a.name }, { key: 'c', header: 'Kind', render: (a) => copy.adapters.category[a.category] }, { key: 'v', header: 'Version', render: (a) => a.version }]} /></Panel>
      </div>
      <Panel title="Counts"><div className="row"><span>{e.counts.cases} cases</span><span>{e.counts.divergences} differing ({pct(e.counts.cases ? e.counts.divergences / e.counts.cases : null)})</span><span>{e.counts.adapter_errors} adapter errors</span>
        <span>{e.counts.metamorphic_violations} relation violations</span><span>{e.counts.witnesses} witnesses</span><span className="grow" />
        <Link to={`/results?experiment=${e.id}`}>Results</Link><Link to={`/comparison?experiment=${e.id}`}>Comparison</Link></div></Panel>
      <Panel title="Stored configuration"><JsonView value={pretty(e.config)} label="configuration" /></Panel>
    </Page>
  );
}

/** Plain-language outcome of a finished run, with the next steps a reader is likely to want. */
function RunVerdict({ e }: { e: Experiment }) {
  const cmp = useApi(['comparison', e.id, 'verdict'], () => api.getComparison(e.id));
  const ads = useApi(['adapters-all'], () => api.listAdapters({ limit: 500 }));
  const found = useApi(['verdict-findings', e.id], () => api.listFindings({ experiment_id: e.id, class: 'semantic_divergence', sort: 'ordinal:asc', limit: 500 }));
  if (!cmp.data || !found.data) return null;
  const items = found.data.items;
  const rows = cmp.data.vs_oracle.map((v) => {
    const mine = items.filter((f) => f.adapter_id === v.adapter_id);
    return { ...v, name: cmp.data!.adapters.find((a) => a.id === v.adapter_id)?.name ?? v.adapter_id.slice(0, 8),
      desc: (ads.data?.items.find((a) => a.id === v.adapter_id)?.description ?? '').replace(/^\[T\d\] /, ''),
      allows: mine.filter((f) => f.direction === 'over_permissive').length, denies: mine.filter((f) => f.direction === 'over_restrictive').length };
  });
  const bad = rows.filter((r) => r.diverge > 0);
  const firstWitness = items.find((f) => f.has_witness);
  const more = found.data.next_cursor ? '+' : '';
  return (
    <section className={`verdict ${bad.length ? 'bad' : 'good'}`} aria-label="Outcome">
      <div className="grow">
        <div className="big">{bad.length
          ? `${bad.length} of ${rows.length} implementations disagree with the policy.`
          : `All ${rows.length} implementations agreed with the policy on all ${e.counts.cases.toLocaleString()} cases.`}</div>
        <ul>{rows.map((r) => (
          <li key={r.adapter_id}><strong>{r.name}</strong>{r.desc ? <span className="muted"> ({r.desc})</span> : null}: {r.diverge === 0
            ? `agreed on all ${r.total.toLocaleString()} cases${r.error ? `, ${r.error} errors` : ''}.`
            : <>disagreed on {r.diverge.toLocaleString()} of {r.total.toLocaleString()} cases.{' '}
              {r.allows > 0 && <><Term k="Over-permissive">allowed {r.allows}{more} requests the policy denies</Term>{r.denies > 0 ? '; ' : '.'}</>}
              {r.denies > 0 && <>denied {r.denies}{more} requests the policy allows.</>}</>}</li>))}</ul>
        {!bad.length && <div className="hint" style={{ marginTop: 6 }}>{copy.results.noDiff(e.counts.cases)}</div>}
        <div className="row" style={{ marginTop: 12 }}>
          {bad.length > 0 && <Link className="btn primary" to={`/results?experiment=${e.id}&diff=1`}><Icon name="list" size={16} />See the differing cases</Link>}
          {firstWitness && <Link className="btn" to={`/witnesses?finding=${firstWitness.id}`}><Icon name="lens" size={16} />Open the first witness</Link>}
          <Link className="btn" to={`/comparison?experiment=${e.id}`}><Icon name="grid" size={16} />Agreement matrix</Link>
        </div>
      </div>
    </section>
  );
}
