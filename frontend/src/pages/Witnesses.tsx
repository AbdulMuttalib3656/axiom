import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import type { Witness } from '../api/types';
import { DataTable, ErrorBanner, JsonView, Kv, Loading, Outcome, Panel } from '../components';
import { copy } from '../copy';
import { useAction, useApi, usePaged } from '../hooks';
import { pretty, type Json } from '../util';
import Page from './Layout';
import { FindingDetailView } from './Results';
import { TraceView } from './Policies';

export default function Witnesses() {
  const [sp, setSp] = useSearchParams(); const fid = sp.get('finding') ?? ''; const wid = sp.get('witness') ?? '';
  const [withOnly, setWithOnly] = useState(true);
  const list = usePaged(['witnesses-pick', withOnly], (cursor) => api.listFindings({ has_witness: withOnly ? true : undefined, class: 'semantic_divergence', sort: 'created_at:desc', limit: 50, cursor }));
  const finding = useApi(['finding', fid], () => api.getFinding(fid), { enabled: !!fid });
  useEffect(() => { if (fid && !wid && finding.data?.witnesses.length) setSp({ finding: fid, witness: finding.data.witnesses[0].id }); }, [fid, wid, finding.data, setSp]);
  return (
    <Page title={copy.witnesses.title}>
      <div className="split">
        <div className="stack">
          <label className="inline"><input type="checkbox" checked={withOnly} onChange={(e) => setWithOnly(e.target.checked)} />Only findings with a witness</label>
          <ErrorBanner error={list.error} onRetry={() => list.refetch()} />
          <div className="list" style={{ maxHeight: '70vh', overflow: 'auto' }}>
            {list.items.map((f) => (
              <button key={f.id} className={`item ${f.id === fid ? 'selected' : ''}`} onClick={() => setSp({ finding: f.id })}>
                <div>{f.experiment_name} · case {f.ordinal}</div><div className="small muted">{f.adapter_name} · {f.direction ? copy.directions[f.direction] : ''}{f.has_witness ? ' · witness' : ''}</div></button>))}
            {!list.items.length && <div className="empty">{list.loading ? copy.loading : withOnly ? copy.witnesses.empty : copy.overview.noFindings}</div>}
          </div>
          {list.more && <button onClick={() => list.loadMore()}>Load more</button>}
        </div>
        <div className="stack">
          {!fid ? <div className="empty">Select a finding.</div> : finding.isLoading ? <Loading /> : finding.error ? <ErrorBanner error={finding.error as Error} /> : finding.data && (
            <>
              <MinimizePanel findingId={fid} witnesses={finding.data.witnesses.map((w) => w.id)} onMade={(id) => setSp({ finding: fid, witness: id })} />
              {wid ? <WitnessView key={wid} id={wid} /> : <div className="empty">{copy.witnesses.empty}</div>}
              <Panel title="Finding"><FindingDetailView id={fid} /></Panel>
            </>)}
        </div>
      </div>
    </Page>
  );
}

function MinimizePanel({ findingId, witnesses, onMade }: { findingId: string; witnesses: string[]; onMade: (id: string) => void }) {
  const act = useAction(); const [o, setO] = useState({ strict_direction: true, policy_shrink: false, max_evals: 2000, max_seconds: 10 });
  return (
    <Panel title="Minimize">
      <div className="row">
        <label className="inline"><input type="checkbox" checked={o.strict_direction} onChange={(e) => setO({ ...o, strict_direction: e.target.checked })} />Strict direction</label>
        <label className="inline"><input type="checkbox" checked={o.policy_shrink} onChange={(e) => setO({ ...o, policy_shrink: e.target.checked })} />Reduce policy too</label>
        <label className="inline">Max evaluations <input type="number" style={{ width: 90 }} min={1} max={20000} value={o.max_evals} onChange={(e) => setO({ ...o, max_evals: +e.target.value })} /></label>
        <label className="inline">Max seconds <input type="number" style={{ width: 70 }} min={1} max={60} value={o.max_seconds} onChange={(e) => setO({ ...o, max_seconds: +e.target.value })} /></label>
        <button className="primary" disabled={act.busy} onClick={async () => { const w = await act.run(() => api.minimizeFinding(findingId, o), [['finding', findingId], ['findings'], ['witnesses-pick']]); if (w) onMade(w.id); }}>{act.busy ? copy.loading : 'Minimize'}</button>
        {witnesses.length > 0 && <span className="hint">{witnesses.length} witness(es) stored for this finding.</span>}
      </div>
      <ErrorBanner error={act.error} />
    </Panel>
  );
}

function WitnessView({ id }: { id: string }) {
  const q = useApi(['witness', id], () => api.getWitness(id)); const act = useAction();
  if (q.isLoading) return <Loading />; if (q.error) return <ErrorBanner error={q.error as Error} onRetry={() => q.refetch()} />;
  const w = q.data as Witness;
  return (
    <>
      <Panel title="Witness" actions={<><button disabled={act.busy} onClick={() => act.run(() => api.reproduceWitness(w.id), [['witness', id], ['finding'], ['findings']])}>{act.busy ? copy.loading : 'Reproduce'}</button>
        <button onClick={() => void navigator.clipboard?.writeText(pretty({ state: w.minimized.state, action: w.minimized.action, policy: w.minimized.policy }))}>Copy as JSON</button></>}>
        <ErrorBanner error={act.error} />
        <div className="row" style={{ marginBottom: 8 }}>
          <span className={`chip ${w.reproduction_status === 'reproduced' ? 'ok' : w.reproduction_status === 'not_reproduced' ? 'bad' : 'diverge'}`}>{copy.witnesses.repro[w.reproduction_status]}</span>
          <span className="chip neutral">{copy.witnesses.minimality[w.minimality]}</span>{w.has_policy_reduction && <span className="chip neutral">Policy reduced</span>}</div>
        {w.reproduction_status === 'not_reproduced' && <div className="banner" style={{ marginBottom: 8 }}>{copy.witnesses.notReproduced}</div>}
        <Kv rows={[['Size', `${w.size_before} → ${w.size_after}`], ['Evaluations', w.evals_used], ['Wall time', `${w.wall_ms} ms`], ['Oracle', <Outcome key="o" v={w.oracle_outcome} />], ['Adapter', <Outcome key="a" v={w.adapter_outcome} />],
          ['Components', <code key="c" className="small">{JSON.stringify((w.size_components as { before: Json; after: Json }).after)}</code>]]} />
        {w.minimality === 'budget_exhausted' && <div className="hint" style={{ marginTop: 6 }}>The search stopped at its budget. The witness reproduces the difference but may not be the smallest.</div>}
      </Panel>
      <div className="cols3">
        <Panel title="Original"><h3 style={{ marginTop: 0 }}>State</h3><JsonView value={w.original.state} /><h3>Action</h3><JsonView value={w.original.action} /></Panel>
        <Panel title="Minimized"><h3 style={{ marginTop: 0 }}>State</h3><JsonView value={w.minimized.state} /><h3>Action</h3><JsonView value={w.minimized.action} />{w.minimized.policy && <><h3>Reduced policy</h3><JsonView value={w.minimized.policy} /></>}</Panel>
        <Panel title="Changes">
          {w.changes.length === 0 ? <div className="muted">No changes: the original case was already minimal.</div> : (
            <div className="tablewrap"><table><tbody>{w.changes.map((c, i) => (
              <tr key={i}><td className="wrap"><code>{c.path}</code></td>
                <td className="wrap">{c.kind === 'removed' ? <span className="diff-removed">{brief(c.before)}</span> : <><span className="diff-removed">{brief(c.before)}</span> → <span className="diff-added">{brief(c.after)}</span></>}</td></tr>))}</tbody></table></div>)}
        </Panel>
      </div>
      <Panel title="Oracle trace for the minimized case"><TraceView trace={w.oracle_trace} /></Panel>
    </>
  );
}
const brief = (v: unknown) => { const s = typeof v === 'string' ? v : JSON.stringify(v); return s.length > 70 ? s.slice(0, 67) + '…' : s; };
