import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { downloadUrl } from '../api/http';
import type { BenchmarkSuiteDetail, CaseRow, FindingSummary } from '../api/types';
import { DataTable, Differs, Drawer, ErrorBanner, Field, JsonView, Kv, Loading, MetricState, Outcome, Panel, StatusChip, Tabs } from '../components';
import { copy } from '../copy';
import { useAction, useApi, usePaged, useSort } from '../hooks';
import { fmtMs, fmtTime, fmtUs, pct, pretty } from '../util';
import Page from './Layout';
import { TraceView } from './Policies';

const TABS = ['Cases', 'Findings', 'Metrics', 'Reports', 'Benchmarks'];

export function ExperimentPicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const exps = usePaged(['experiments-pick'], (cursor) => api.listExperiments({ limit: 100, sort: 'created_at:desc', cursor }));
  return (
    <label className="inline">Experiment <select value={value} onChange={(e) => onChange(e.target.value)} aria-label="Experiment">
      <option value="">{exps.items.length ? 'Select…' : 'No experiments'}</option>{exps.items.map((e) => <option key={e.id} value={e.id}>{e.name} · {copy.status[e.status]} · {e.counts.cases} cases</option>)}</select></label>
  );
}

export default function Results() {
  const [sp, setSp] = useSearchParams(); const eid = sp.get('experiment') ?? ''; const [tab, setTab] = useState(eid ? 'Cases' : 'Cases');
  const exp = useApi(['experiment', eid], () => api.getExperiment(eid), { enabled: !!eid });
  return (
    <Page title="Results" lede={copy.lede.results} ctx={exp.data ? `${exp.data.policy_name} v${exp.data.policy_version} · ${copy.strategy[exp.data.strategy]} · seed ${exp.data.seed}` : undefined}
      actions={<ExperimentPicker value={eid} onChange={(v) => setSp(v ? { experiment: v } : {})} />}>
      <Tabs tabs={TABS} value={tab} onChange={setTab} />
      <p className="tabhelp">{copy.results.tabHelp[tab]}</p>
      {tab === 'Benchmarks' ? <Benchmarks /> : !eid ? <div className="empty">Choose an experiment in the menu at the top right. Nothing listed yet? <Link to="/">Run the sample check</Link>.</div> : exp.isLoading ? <Loading /> :
        exp.error ? <ErrorBanner error={exp.error as Error} onRetry={() => exp.refetch()} /> : exp.data && (
          tab === 'Cases' ? <Cases exp={exp.data} /> : tab === 'Findings' ? <Findings eid={eid} /> : tab === 'Metrics' ? <Metrics eid={eid} /> : <Reports eid={eid} status={exp.data.status} />)}
    </Page>
  );
}

function Cases({ exp }: { exp: NonNullable<ReturnType<typeof useApi<import('../api/types').Experiment>>['data']> }) {
  const [qs] = useSearchParams(); const [diff, setDiff] = useState(qs.get('diff') === '1'); const [adapter, setAdapter] = useState(''); const [origin, setOrigin] = useState(''); const [oo, setOo] = useState(''); const [wit, setWit] = useState(false);
  const { sort, toggle } = useSort('ordinal:asc'); const [open, setOpen] = useState<string | null>(null);
  const list = usePaged(['cases', exp.id, diff, adapter, origin, oo, wit, sort], (cursor) => api.listCases(exp.id, { diverges: diff ? true : undefined, adapter_id: adapter || undefined, origin: origin || undefined, oracle_outcome: oo || undefined, has_witness: wit ? true : undefined, sort, limit: 100, cursor }), true, exp.status === 'running' ? 3000 : false);
  const cols = [
    { key: 'n', header: '#', sort: 'ordinal', num: true, render: (c: CaseRow) => c.ordinal },
    { key: 'o', header: 'Origin', render: (c: CaseRow) => c.mr_id ? `${c.origin} (${c.mr_id})` : c.origin },
    { key: 'or', header: 'Policy says', sort: 'oracle_outcome', render: (c: CaseRow) => <Outcome v={c.oracle_outcome} /> },
    ...exp.adapters.filter((a) => !adapter || a.id === adapter).map((a) => ({ key: a.id, header: a.name, render: (c: CaseRow) => <Outcome v={c.results.find((r) => r.adapter_id === a.id)?.outcome} /> })),
    { key: 'd', header: 'Differs', render: (c: CaseRow) => <Differs v={c.diverges} /> }, { key: 'w', header: 'Witness', render: (c: CaseRow) => (c.has_witness ? <span className="chip ok">yes</span> : <span className="muted">—</span>) },
  ];
  return (
    <>
      <div className="row">
        <label className="inline"><input type="checkbox" checked={diff} onChange={(e) => setDiff(e.target.checked)} />Differing only</label>
        <label className="inline">Adapter <select value={adapter} onChange={(e) => setAdapter(e.target.value)}><option value="">All</option>{exp.adapters.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
        <label className="inline">Origin <select value={origin} onChange={(e) => setOrigin(e.target.value)}><option value="">All</option>{['boundary', 'random', 'metamorphic', 'supplied'].map((o) => <option key={o}>{o}</option>)}</select></label>
        <label className="inline">Policy says <select value={oo} onChange={(e) => setOo(e.target.value)}><option value="">All</option><option value="ALLOW">Allow</option><option value="DENY">Deny</option></select></label>
        <label className="inline"><input type="checkbox" checked={wit} onChange={(e) => setWit(e.target.checked)} />Has witness</label>
      </div>
      <ErrorBanner error={list.error} onRetry={() => list.refetch()} />
      <DataTable rows={list.items} rowKey={(c) => c.id} cols={cols} sort={sort} onSort={toggle} loading={list.loading} more={list.more} onMore={() => list.loadMore()} loadingMore={list.loadingMore} onRow={(c) => setOpen(c.id)} selected={open}
        empty={exp.counts.cases && !diff && !adapter && !origin && !oo && !wit && exp.counts.divergences === 0 ? copy.results.noDiff(exp.counts.cases) : copy.results.noCases} />
      {open && <Drawer title="Case" onClose={() => setOpen(null)}><CaseDetailView id={open} /></Drawer>}
    </>
  );
}

export function CaseDetailView({ id }: { id: string }) {
  const q = useApi(['case', id], () => api.getCase(id));
  if (q.isLoading) return <Loading />; if (q.error) return <ErrorBanner error={q.error as Error} onRetry={() => q.refetch()} />;
  const c = q.data!;
  return (
    <>
      <Kv rows={[['Case', `#${c.ordinal} · ${c.origin}${c.mr_id ? ` (${c.mr_id})` : ''}`], ['Case seed', c.case_seed], ['Oracle', <Outcome key="o" v={c.oracle_outcome} />], ['Oracle time', fmtUs(c.oracle_duration_us)], ['Parent case', c.parent_case_id ?? '—']]} />
      <h3>Adapter responses</h3>
      <DataTable rows={c.results} rowKey={(r) => r.adapter_id} cols={[{ key: 'n', header: 'Adapter', render: (r) => r.adapter_name }, { key: 'o', header: 'Decision', render: (r) => <Outcome v={r.outcome} /> }, { key: 'd', header: 'Differs', render: (r) => <Differs v={r.diverges} /> },
        { key: 'e', header: 'Error', render: (r) => (r.error_kind ? `${r.error_kind}: ${r.error_message ?? ''}` : '') }, { key: 't', header: 'Time', num: true, render: (r) => fmtUs(r.duration_us) }]} />
      <h3>Oracle trace</h3><TraceView trace={c.oracle_trace} />
      <h3>State</h3><JsonView value={c.state} label="state" /><h3>Action</h3><JsonView value={c.action} label="action" />
      {c.findings.length > 0 && <><h3>Findings</h3><ul style={{ margin: 0, paddingLeft: 18 }}>{c.findings.map((f) => <li key={f.id}>{copy.classes[f.class]} — {f.adapter_name}{f.direction ? ` (${copy.directions[f.direction]})` : ''}</li>)}</ul></>}
    </>
  );
}

function Findings({ eid }: { eid: string }) {
  const [cls, setCls] = useState(''); const [dir, setDir] = useState(''); const [wit, setWit] = useState(false); const { sort, toggle } = useSort('ordinal:asc'); const [open, setOpen] = useState<string | null>(null);
  const list = usePaged(['findings', eid, cls, dir, wit, sort], (cursor) => api.listFindings({ experiment_id: eid, class: cls || undefined, direction: dir || undefined, has_witness: wit ? true : undefined, sort, limit: 100, cursor }));
  return (
    <>
      <div className="row">
        <label className="inline">Class <select value={cls} onChange={(e) => setCls(e.target.value)}><option value="">All</option>{Object.entries(copy.classes).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="inline">Direction <select value={dir} onChange={(e) => setDir(e.target.value)}><option value="">All</option>{Object.entries(copy.directions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="inline"><input type="checkbox" checked={wit} onChange={(e) => setWit(e.target.checked)} />Has witness</label>
      </div>
      <ErrorBanner error={list.error} onRetry={() => list.refetch()} />
      <DataTable rows={list.items} rowKey={(f: FindingSummary) => f.id} sort={sort} onSort={toggle} loading={list.loading} more={list.more} onMore={() => list.loadMore()} loadingMore={list.loadingMore} onRow={(f) => setOpen(f.id)} selected={open} empty={copy.overview.noFindings} cols={[
        { key: 'n', header: 'Case', sort: 'ordinal', num: true, render: (f) => f.ordinal }, { key: 'a', header: 'Adapter', render: (f) => f.adapter_name }, { key: 'c', header: 'Class', render: (f) => copy.classes[f.class] },
        { key: 'd', header: 'Direction', render: (f) => (f.direction ? copy.directions[f.direction] : '') }, { key: 'o', header: 'Oracle', render: (f) => <Outcome v={f.oracle_outcome} /> }, { key: 'x', header: 'Adapter', render: (f) => <Outcome v={f.adapter_outcome} /> },
        { key: 'm', header: 'Relation', render: (f) => f.mr_id ?? '' }, { key: 'r', header: 'Reproducibility', render: (f) => copy.witnesses.repro[f.reproducibility] }, { key: 'w', header: 'Witness', render: (f) => (f.has_witness ? <span className="chip ok">yes</span> : <span className="muted">—</span>) }]} />
      {open && <Drawer title="Finding" onClose={() => setOpen(null)}><FindingDetailView id={open} /></Drawer>}
    </>
  );
}

export function FindingDetailView({ id }: { id: string }) {
  const q = useApi(['finding', id], () => api.getFinding(id)); const act = useAction(); const prov = useApi(['provider'], () => api.getProviderStatus()); const [expl, setExpl] = useState<string | null>(null);
  if (q.isLoading) return <Loading />; if (q.error) return <ErrorBanner error={q.error as Error} onRetry={() => q.refetch()} />;
  const f = q.data!;
  return (
    <>
      <Kv rows={[['Class', copy.classes[f.class]], ['Adapter', f.adapter_name], ['Direction', f.direction ? copy.directions[f.direction] : '—'], ['Case', `#${f.ordinal}`], ['Reproducibility', copy.witnesses.repro[f.reproducibility]]]} />
      <div className="row">
        {f.class === 'semantic_divergence' && <button className="primary" disabled={act.busy} onClick={() => act.run(() => api.minimizeFinding(f.id, { strict_direction: true, policy_shrink: false, max_evals: 2000, max_seconds: 10 }), [['finding', id], ['findings'], ['witnesses-pick']])}>{act.busy ? copy.loading : 'Minimize'}</button>}
        {f.witnesses.map((w) => <Link key={w.id} to={`/witnesses?witness=${w.id}&finding=${f.id}`}>Witness ({w.size_before} → {w.size_after})</Link>)}
        {prov.data?.groq.configured && <button disabled={act.busy} onClick={async () => { const r = await act.run(() => api.explainFinding({ finding_id: f.id })); if (r) setExpl(r.text); }}>Explain finding (Groq)</button>}
      </div>
      <ErrorBanner error={act.error} />{expl && <div className="banner info"><div><div className="hint">{copy.groqNote}</div>{expl}</div></div>}
      <CaseDetailView id={f.case.id} />
    </>
  );
}

function Metrics({ eid }: { eid: string }) {
  const q = useApi(['metrics', eid], () => api.getExperimentMetrics(eid), { poll: () => 4000 });
  if (q.isLoading) return <Loading />;
  const items = q.data?.items ?? [];
  const notRun = items.every((m) => m.status === 'configured' || m.status === 'not_measured');
  return (
    <>
      {notRun && <div className="hint">{copy.results.noMetrics}</div>}
      <DataTable rows={items} rowKey={(m) => m.key} cols={[{ key: 'l', header: 'Metric', render: (m) => m.label }, { key: 's', header: 'State', render: (m) => <MetricState s={m.status} /> },
        { key: 'v', header: 'Value', wrap: true, render: (m) => (m.value === null || m.status !== 'measured' ? '—' : typeof m.value === 'object' ? <code className="small">{JSON.stringify(m.value)}</code> : String(m.value)) },
        { key: 'u', header: 'Unit', render: (m) => m.unit ?? '' }, { key: 'p', header: 'Provenance', render: (m) => <span className="mono small" title={JSON.stringify(m.provenance)}>seed {(m.provenance as { seed?: number }).seed ?? '—'}</span> }]} />
    </>
  );
}

function Reports({ eid, status }: { eid: string; status: string }) {
  const list = usePaged(['reports', eid], (cursor) => api.listReports(eid, { sort: 'created_at:desc', limit: 50, cursor })); const act = useAction();
  const make = (format: 'json' | 'md' | 'html') => act.run(() => api.createReport(eid, { format }), [['reports', eid]]);
  return (
    <>
      <div className="row"><span>Generate report:</span>
        {([['json', 'JSON'], ['md', 'Markdown'], ['html', 'HTML']] as const).map(([f, l]) => <button key={f} disabled={act.busy || status === 'queued' || status === 'running'} onClick={() => make(f)}>{l}</button>)}
        {(status === 'queued' || status === 'running') && <span className="hint">Available when the experiment has finished.</span>}</div>
      <ErrorBanner error={act.error} />
      <DataTable rows={list.items} rowKey={(r) => r.id} loading={list.loading} empty="No reports generated." cols={[{ key: 'f', header: 'Format', render: (r) => r.format }, { key: 'c', header: 'Created', render: (r) => fmtTime(r.created_at) },
        { key: 's', header: 'Size', num: true, render: (r) => `${r.size_bytes.toLocaleString()} B` }, { key: 'h', header: 'SHA-256', render: (r) => <code>{r.content_hash.slice(0, 12)}</code> },
        { key: 'd', header: '', render: (r) => <a href={downloadUrl(r.id)} download>Download</a> }]} />
    </>
  );
}

function Benchmarks() {
  const list = usePaged(['suites'], (cursor) => api.listBenchmarkSuites({ sort: 'created_at:desc', limit: 20, cursor }), true, 4000); const act = useAction(); const [sel, setSel] = useState<string | null>(null);
  const [mismatch, setMismatch] = useState(false);
  const active = list.items.some((s) => s.status === 'running' || s.status === 'queued');
  const start = async (postHoc: boolean) => {
    const r = await act.run(() => api.runBenchmark({ post_hoc: postHoc }), [['suites']]);
    if (r) { setSel(r.id); setMismatch(false); }
  };
  const err = act.error;
  const mm = err?.code === 'benchmark_manifest_mismatch';
  return (
    <>
      <div className="row"><button className="primary" disabled={act.busy || active} onClick={() => { setMismatch(false); void start(false); }}>Run benchmark</button>
        <span className="hint">Runs the frozen manifest (benchmarks/MANIFEST.json). Results are computed from stored trials.</span></div>
      {err && !mm && <ErrorBanner error={err} />}
      {mm && <div className="banner warn"><div className="grow">{err!.message} {mismatch ? '' : copy.results.benchHash}</div><button onClick={() => void start(true)}>Run as post hoc</button></div>}
      <DataTable rows={list.items} rowKey={(s) => s.id} selected={sel} onRow={(s) => setSel(s.id)} loading={list.loading} empty="No benchmark suites have been run." cols={[
        { key: 'c', header: 'Created', render: (s) => fmtTime(s.created_at) }, { key: 's', header: 'Status', render: (s) => <StatusChip s={s.status} /> },
        { key: 'p', header: 'Progress', num: true, render: (s) => `${s.done} / ${s.total}` }, { key: 'h', header: 'Manifest', render: (s) => <code>{s.manifest_checksum.slice(0, 12)}</code> }, { key: 'ph', header: '', render: (s) => (s.post_hoc ? <span className="chip diverge">Post hoc</span> : '') }]} />
      {sel && <SuiteDetail id={sel} />}
    </>
  );
}

function SuiteDetail({ id }: { id: string }) {
  const q = useApi(['suite', id], () => api.getBenchmarkSuite(id), { poll: (d) => (d && (d.status === 'running' || d.status === 'queued') ? 2000 : false) }); const act = useAction();
  const [budget, setBudget] = useState(1000);
  const d = q.data as BenchmarkSuiteDetail | undefined;
  const metrics = useMemo(() => Object.fromEntries((d?.metrics ?? []).map((m) => [m.key, m])), [d]);
  if (q.isLoading) return <Loading />; if (!d) return <ErrorBanner error={q.error as Error} />;
  const running = d.status === 'running' || d.status === 'queued';
  return (
    <Panel title={`Suite ${d.id.slice(0, 8)}`} actions={<>{d.post_hoc && <span className="chip diverge">Post hoc</span>}<StatusChip s={d.status} />{running && <button disabled={act.busy} onClick={() => act.run(() => api.cancelBenchmark(d.id), [['suite', id]])}>Cancel</button>}</>}>
      <div className="progress" role="progressbar" aria-valuenow={d.done} aria-valuemax={d.total} aria-label="Benchmark progress"><div style={{ width: `${d.total ? (100 * d.done) / d.total : 0}%` }} /></div>
      <div className="hint" style={{ margin: '6px 0 12px' }}>{d.done} of {d.total} units · manifest <code>{d.manifest_checksum}</code>{d.error ? ` · ${d.error}` : ''}</div>
      <ErrorBanner error={act.error} />
      <div className="row" style={{ marginBottom: 6 }}><h3 style={{ margin: 0 }}>Detection rate by tier</h3><label className="inline">Budget <select value={budget} onChange={(e) => setBudget(+e.target.value)}>{[100, 1000, 10000].map((b) => <option key={b} value={b}>{b.toLocaleString()} cases</option>)}</select></label></div>
      <DataTable rows={d.tiers.filter((t) => t.budget === budget)} rowKey={(t) => `${t.tier}${t.strategy}`} empty={copy.results.noMetrics} cols={[
        { key: 't', header: 'Tier', render: (t) => t.tier }, { key: 's', header: 'Strategy', render: (t) => copy.strategy[t.strategy] }, { key: 'm', header: 'Mean detection', num: true, render: (t) => pct(t.mean_detection) },
        { key: 'ci', header: '95% CI (bootstrap over faults)', num: true, render: (t) => (t.ci_low == null ? '—' : `${pct(t.ci_low)} – ${pct(t.ci_high)}`) }]} />
      <h3>Equivalent variants</h3>
      <DataTable rows={d.false_divergence} rowKey={(r) => `${r.strategy}${r.budget}`} empty="Not measured." cols={[{ key: 's', header: 'Strategy', render: (r) => copy.strategy[r.strategy] }, { key: 'b', header: 'Budget', num: true, render: (r) => r.budget.toLocaleString() },
        { key: 'd', header: 'Trials with a divergence', num: true, render: (r) => `${r.divergences} of ${r.trials}` }, { key: 'u', header: 'One-sided 95% upper bound', num: true, render: (r) => pct(r.upper_bound_95, 2) }]} />
      <h3>Ablations</h3>
      {(['ablation_a1_boundary_vs_random', 'ablation_a2_metamorphic'] as const).map((k) => metrics[k] && (
        <div key={k} style={{ marginBottom: 12 }}><div className="small muted" style={{ marginBottom: 4 }}>{metrics[k].label}</div>
          <DataTable rows={((metrics[k].value as Array<{ tier: string; budget: number; mean_difference: number | null; ci_low: number | null; ci_high: number | null; faults: number }>) ?? []).filter((r) => r.budget === budget)} rowKey={(r) => r.tier}
            cols={[{ key: 't', header: 'Tier', render: (r) => r.tier }, { key: 'd', header: 'Mean difference', num: true, render: (r) => pct(r.mean_difference) }, { key: 'c', header: '95% CI', num: true, render: (r) => (r.ci_low == null ? '—' : `${pct(r.ci_low)} – ${pct(r.ci_high)}`) }, { key: 'f', header: 'Faults', num: true, render: (r) => r.faults }]} /></div>))}
      {metrics.ablation_a3_minimization && <KvMetric m={metrics.ablation_a3_minimization} />}
      {metrics.ablation_a5_family_removal && (
        <div style={{ marginBottom: 12 }}><div className="small muted" style={{ marginBottom: 4 }}>{metrics.ablation_a5_family_removal.label}</div>
          <DataTable rows={(metrics.ablation_a5_family_removal.value as Array<{ family_disabled: string; faults_tagged: number; mean_detection_full: number | null; mean_detection_without_family: number | null }>) ?? []} rowKey={(r) => r.family_disabled}
            cols={[{ key: 'f', header: 'Family disabled', render: (r) => FAMILY(r.family_disabled) }, { key: 'n', header: 'Faults tagged', num: true, render: (r) => r.faults_tagged }, { key: 'a', header: 'Detection, all families', num: true, render: (r) => pct(r.mean_detection_full) }, { key: 'b', header: 'Detection, family disabled', num: true, render: (r) => pct(r.mean_detection_without_family) }]} /></div>)}
      {metrics.ablation_a4_llm_scenarios && <div className="hint">A4 (Groq-proposed scenarios): <MetricState s={metrics.ablation_a4_llm_scenarios.status} /> Optional and non-deterministic; excluded from the benchmark.</div>}
      <h3>Per-fault detection ({d.per_fault.length ? 'share of seeds that detect the fault' : 'no trials yet'})</h3>
      <DataTable rows={d.per_fault.filter((r) => r.budget === budget)} rowKey={(r) => `${r.fault_id}${r.strategy}`} empty={copy.results.noMetrics} cols={[
        { key: 'f', header: 'Fault', render: (r) => r.fault_id }, { key: 't', header: 'Tier', render: (r) => r.tier }, { key: 's', header: 'Strategy', render: (r) => copy.strategy[r.strategy] },
        { key: 'tags', header: 'Features', render: (r) => r.feature_tags.join(', ') }, { key: 'd', header: 'Detected', num: true, render: (r) => `${r.detected_seeds} of ${r.seeds}` },
        { key: 'm', header: 'Median cases to first divergence', num: true, render: (r) => r.median_cases_to_first_divergence ?? '—' }]} />
    </Panel>
  );
}
const FAMILY = (f: string) => f.charAt(0).toUpperCase() + f.slice(1);

function KvMetric({ m }: { m: { label: string; value: unknown } }) {
  const v = m.value as Record<string, number> | null; if (!v) return null;
  return <div style={{ marginBottom: 12 }}><div className="small muted" style={{ marginBottom: 4 }}>{m.label}</div>
    <Kv rows={[['Witnesses', v.witnesses], ['Mean size without minimization (original case)', v.mean_size_before.toFixed(1)], ['Mean size with minimization', v.mean_size_after.toFixed(1)], ['Mean ratio', v.mean_ratio.toFixed(2)],
      ['Mean evaluations', Math.round(v.mean_evals)], ['Mean wall time', fmtMs(Math.round(v.mean_wall_ms))], ['Reproduced 3 of 3', `${v.reproduced_3_of_3} of ${v.witnesses}`], ['1-minimal', `${v.one_minimal} of ${v.witnesses}`]]} /></div>;
}
export { pretty, Field };
