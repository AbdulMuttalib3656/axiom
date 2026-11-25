import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { DataTable, Differs, Drawer, ErrorBanner, Loading, Outcome, Panel } from '../components';
import { copy } from '../copy';
import { useApi, usePaged } from '../hooks';
import Page from './Layout';
import { CaseDetailView, ExperimentPicker } from './Results';

export default function Comparison() {
  const [sp, setSp] = useSearchParams(); const eid = sp.get('experiment') ?? '';
  const exp = useApi(['experiment', eid], () => api.getExperiment(eid), { enabled: !!eid });
  // the key follows the run's progress; keep the current matrix on screen while a newer one loads
  const cmp = useApi(['comparison', eid, exp.data?.status, exp.data?.counts.cases], () => api.getComparison(eid), { enabled: !!eid, keep: true });
  const [drill, setDrill] = useState<{ adapter?: string; label: string } | null>(null); const [open, setOpen] = useState<string | null>(null);
  const c = cmp.data;
  const name = (id: string) => c?.adapters.find((a) => a.id === id)?.name ?? id.slice(0, 8);
  return (
    <Page title={copy.comparison.title} lede={copy.lede.comparison} ctx={exp.data ? `${exp.data.policy_name} v${exp.data.policy_version} · ${exp.data.counts.cases} cases` : undefined} actions={<ExperimentPicker value={eid} onChange={(v) => { setSp(v ? { experiment: v } : {}); setDrill(null); }} />}>
      {!eid ? <div className="empty">{copy.comparison.empty}</div> : cmp.isLoading ? <Loading /> : cmp.error ? <ErrorBanner error={cmp.error as Error} onRetry={() => cmp.refetch()} /> : c && (
        c.adapters.length < 2 ? <div className="empty">{copy.comparison.empty}</div> : (
          <>
            <Panel title="Agreement matrix">
              <div className="tablewrap"><table className="matrix"><thead><tr><th>Implementation</th><th>Policy (oracle)</th>{c.adapters.map((a) => <th key={a.id}>{a.name}</th>)}</tr></thead><tbody>
                <tr><th>Policy (oracle)</th><td className="muted">—</td>{c.adapters.map((a) => { const v = c.vs_oracle.find((x) => x.adapter_id === a.id)!; return <Cell key={a.id} agree={v.agree} diff={v.diverge} err={v.error} onClick={() => setDrill({ adapter: a.id, label: `${a.name} against the oracle` })} />; })}</tr>
                {c.adapters.map((r) => (
                  <tr key={r.id}><th>{r.name}</th>
                    {(() => { const v = c.vs_oracle.find((x) => x.adapter_id === r.id)!; return <Cell agree={v.agree} diff={v.diverge} err={v.error} onClick={() => setDrill({ adapter: r.id, label: `${r.name} against the oracle` })} />; })()}
                    {c.adapters.map((col) => {
                      if (col.id === r.id) return <td key={col.id} className="muted">—</td>;
                      const p = c.pairs.find((x) => (x.a === r.id && x.b === col.id) || (x.a === col.id && x.b === r.id));
                      return p ? <Cell key={col.id} agree={p.agree} diff={p.diverge} err={p.error} onClick={() => setDrill({ label: `${r.name} and ${col.name}`, adapter: undefined })} /> : <td key={col.id}>—</td>;
                    })}</tr>))}
              </tbody></table></div>
              <div className="hint" style={{ marginTop: 6 }}>{c.vs_oracle.every((v) => v.diverge === 0) ? `${copy.results.noDiff(exp.data?.counts.cases ?? 0)} ` : `${(exp.data?.counts.cases ?? 0).toLocaleString()} sampled cases. `}Cells show agree · differ · error counts. Click a cell to list cases.</div>
            </Panel>
            {drill && <DrillDown eid={eid} adapter={drill.adapter} label={drill.label} onOpen={setOpen} />}
            {open && <Drawer title="Case" onClose={() => setOpen(null)}><CaseDetailView id={open} /></Drawer>}
          </>))}
      <div style={{ display: 'none' }}>{name('')}</div>
    </Page>
  );
}

function Cell({ agree, diff, err, onClick }: { agree: number; diff: number; err: number; onClick: () => void }) {
  return <td className="cell" role="button" tabIndex={0} onClick={onClick} onKeyDown={(e) => { if (e.key === 'Enter') onClick(); }}>{`${agree} agree · ${diff} differ · ${err} error`}</td>;
}

function DrillDown({ eid, adapter, label, onOpen }: { eid: string; adapter?: string; label: string; onOpen: (id: string) => void }) {
  const list = usePaged(['drill', eid, adapter], (cursor) => api.listCases(eid, { diverges: true, adapter_id: adapter, sort: 'ordinal:asc', limit: 50, cursor }));
  return (
    <Panel title={`Differing cases: ${label}`}>
      {adapter === undefined && <div className="hint" style={{ marginBottom: 6 }}>Showing cases where any adapter differs from the oracle.</div>}
      <DataTable rows={list.items} rowKey={(c) => c.id} loading={list.loading} more={list.more} onMore={() => list.loadMore()} onRow={(c) => onOpen(c.id)} empty="No differing cases." cols={[
        { key: 'n', header: '#', num: true, render: (c) => c.ordinal }, { key: 'o', header: 'Oracle', render: (c) => <Outcome v={c.oracle_outcome} /> },
        { key: 'r', header: 'Adapters', render: (c) => <span className="row" style={{ gap: 4 }}>{c.results.map((r) => <span key={r.adapter_id} title={r.adapter_name}><Outcome v={r.outcome} /></span>)}</span> }, { key: 'd', header: 'Differs', render: (c) => <Differs v={c.diverges} /> }]} />
    </Panel>
  );
}
