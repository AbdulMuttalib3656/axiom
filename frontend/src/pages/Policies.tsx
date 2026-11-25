import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import type { EvaluateResult, PolicyVersion, ValidationResult } from '../api/types';
import { Confirm, DataTable, ErrorBanner, Field, JsonView, Loading, Outcome, Panel, Differs } from '../components';
import { copy } from '../copy';
import { useAction, useApi, useDebounced, usePaged, useSort } from '../hooks';
import { blankCase, exprToText, fmtTime, fmtUs, NEW_POLICY_TEMPLATE, pretty, saveFile, short, type Json } from '../util';
import { EXAMPLES, exampleById } from '../examples';
import Page from './Layout';

export default function Policies() {
  const [sp, setSp] = useSearchParams(); const pid = sp.get('policy');
  const [search, setSearch] = useState(''); const q = useDebounced(search, 300); const { sort, toggle } = useSort('updated_at:desc');
  const list = usePaged(['policies', q, sort], (cursor) => api.listPolicies({ q: q || undefined, sort, limit: 30, cursor }));
  const create = useAction(); const [newName, setNewName] = useState(''); const [showNew, setShowNew] = useState(sp.get('new') === '1');
  const [startFrom, setStartFrom] = useState('');
  return (
    <Page title={copy.policies.title} lede={copy.lede.policies} actions={<button className="primary" onClick={() => setShowNew((s) => !s)}>{copy.policies.newPolicy}</button>}>
      <div className="split">
        <div className="stack">
          {showNew && (
            <Panel title={copy.policies.newPolicy}>
              <form className="stack" onSubmit={async (e) => {
                e.preventDefault(); const ex = exampleById(startFrom);
                const p = await create.run(async () => {
                  const pol = await api.createPolicy({ name: newName.trim(), description: ex ? ex.summary : '' });
                  if (ex) await api.createPolicyVersion(pol.id, { ir: ex.ir, note: `from example ${ex.id}` });
                  return pol;
                }, [['policies'], ['overview']]);
                if (p) { setNewName(''); setStartFrom(''); setShowNew(false); setSp({ policy: p.id }); } }}>
                <Field label={copy.policies.startFrom} hint={exampleById(startFrom)?.summary ?? 'A one-rule template you can edit.'}>
                  <select value={startFrom} onChange={(e) => { setStartFrom(e.target.value); const ex = exampleById(e.target.value); if (ex && !newName.trim()) setNewName(ex.title); }}>
                    <option value="">Blank template</option>{EXAMPLES.map((x) => <option key={x.id} value={x.id}>Example: {x.title}</option>)}</select></Field>
                <Field label="Name"><input value={newName} onChange={(e) => setNewName(e.target.value)} maxLength={128} required autoFocus /></Field>
                <ErrorBanner error={create.error} /><button className="primary" disabled={create.busy || !newName.trim()}>Create</button>
              </form>
            </Panel>)}
          <input aria-label={copy.policies.filter} placeholder={copy.policies.filter} value={search} onChange={(e) => setSearch(e.target.value)} />
          <ErrorBanner error={list.error} onRetry={() => list.refetch()} />
          <div className="row small muted"><span>Sort:</span>{[['updated_at', 'Updated'], ['name', 'Name'], ['created_at', 'Created']].map(([f, l]) => <button key={f} className="link" onClick={() => toggle(f)}>{l}{sort.startsWith(f) ? (sort.endsWith('desc') ? ' ↓' : ' ↑') : ''}</button>)}</div>
          <div className="list">
            {list.items.map((p) => (
              <button key={p.id} className={`item ${p.id === pid ? 'selected' : ''}`} onClick={() => setSp({ policy: p.id })}>
                <div>{p.name}</div><div className="small muted">{p.version_count} versions · {p.experiment_count} experiments</div></button>))}
            {!list.items.length && <div className="empty">{list.loading ? copy.loading : copy.policies.empty}</div>}
          </div>
          {list.more && <button onClick={() => list.loadMore()} disabled={list.loadingMore}>Load more</button>}
        </div>
        {pid ? <PolicyDetail key={pid} id={pid} onDeleted={() => setSp({})} /> : (
          <div className="panel"><div className="body stack" style={{ padding: 24 }}>
            <h2 style={{ margin: 0 }}>Select a policy, or create one</h2>
            <div className="muted">New here? Create a policy from one of the bundled examples: it is saved and ready to test in one step.</div>
            <div className="row"><button className="primary" onClick={() => { setShowNew(true); setStartFrom('transfer-v1'); if (!newName.trim()) setNewName('Agent funds transfer'); }}>Create from an example</button></div>
          </div></div>)}
      </div>
    </Page>
  );
}

function PolicyDetail({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const pol = useApi(['policy', id], () => api.getPolicy(id));
  const versions = usePaged(['versions', id], (cursor) => api.listPolicyVersions(id, { sort: 'version:desc', limit: 50, cursor }));
  const [vid, setVid] = useState<string | null>(null);
  const cur = useApi(['version', vid], () => api.getPolicyVersion(vid!), { enabled: !!vid });
  const [text, setText] = useState(pretty(NEW_POLICY_TEMPLATE)); const [dirty, setDirty] = useState(false);
  const act = useAction(); const [confirmDel, setConfirmDel] = useState(false);
  const [rename, setRename] = useState<{ name: string; description: string } | null>(null);

  useEffect(() => { if (!vid && versions.items.length) setVid(versions.items[0].id); }, [versions.items, vid]);
  useEffect(() => { if (cur.data && !dirty) setText(pretty(cur.data.ir)); }, [cur.data, dirty]);

  const parsed = useMemo(() => { try { return { ir: JSON.parse(text) as Json, err: null as string | null }; } catch (e) { return { ir: null, err: (e as Error).message }; } }, [text]);
  const debounced = useDebounced(parsed.ir, 400);
  const validation = useApi<ValidationResult>(['validate', JSON.stringify(debounced)], () => api.validatePolicy({ ir: debounced as Json }), { enabled: !!debounced });
  const v = validation.data;

  const save = async () => {
    const r = await act.run(() => api.createPolicyVersion(id, { ir: parsed.ir as Json }), [['versions', id], ['policy', id], ['policies'], ['overview']]);
    if (r) { setVid(r.id); setDirty(false); }
  };
  if (pol.isLoading) return <Loading />;
  if (pol.error) return <ErrorBanner error={pol.error as Error} onRetry={() => pol.refetch()} />;
  const p = pol.data!;
  return (
    <div className="stack">
      <Panel title={p.name} actions={<>
        <button onClick={() => setRename({ name: p.name, description: p.description })}>Rename</button>
        <button className="danger" onClick={() => setConfirmDel(true)}>{copy.policies.del}</button></>}>
        {rename ? (
          <form className="stack" onSubmit={async (e) => { e.preventDefault(); const r = await act.run(() => api.updatePolicy(id, rename), [['policy', id], ['policies']]); if (r) setRename(null); }}>
            <Field label="Name"><input value={rename.name} onChange={(e) => setRename({ ...rename, name: e.target.value })} required maxLength={128} /></Field>
            <Field label="Description"><input value={rename.description} onChange={(e) => setRename({ ...rename, description: e.target.value })} maxLength={2000} /></Field>
            <div className="row"><button className="primary" disabled={act.busy}>Save</button><button type="button" onClick={() => setRename(null)}>Cancel</button></div>
          </form>) : <div className="muted">{p.description || 'No description.'} · {p.version_count} versions · created {fmtTime(p.created_at)}</div>}
        <ErrorBanner error={act.error} />
      </Panel>
      {confirmDel && <Confirm title={copy.policies.del} confirmLabel="Delete" body={copy.policies.delConfirm(p.name, p.version_count)} onCancel={() => setConfirmDel(false)}
        onConfirm={async () => { setConfirmDel(false); const r = await act.run(async () => { await api.deletePolicy(id); return true; }, [['policies'], ['overview']]); if (r) onDeleted(); }} />}
      <div className="cols2">
        <Panel title="Versions" bodyClass="">
          <div className="list">{versions.items.map((x) => (
            <button key={x.id} className={`item ${x.id === vid ? 'selected' : ''}`} onClick={() => { setVid(x.id); setDirty(false); }}>
              <div>Version {x.version} <span className="muted mono">{x.checksum.slice(0, 12)}</span></div><div className="small muted">{x.rule_count} rules · {fmtTime(x.created_at)}{x.note ? ` · ${x.note}` : ''}</div></button>))}
            {!versions.items.length && <div className="empty">No versions yet. Edit the IR and save.</div>}</div>
        </Panel>
        <Panel title="Rules">
          {(parsed.ir?.rules as Json[] | undefined)?.length ? (parsed.ir!.rules as Json[]).map((r, i) => (
            <div key={i} style={{ marginBottom: 8 }}><span className={`chip ${r.effect === 'permit' ? 'allow' : 'deny'}`}>{r.effect}</span> <code>{r.id}</code> on <code>{r.action}</code>
              <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>{(r.conditions as Json[]).map((c, j) => <li key={j} className="small mono">{exprToText(c)}</li>)}</ul></div>)) : <div className="muted">No rules in the current IR.</div>}
        </Panel>
      </div>
      <Panel title="Policy definition" actions={<>
        <select aria-label={copy.policies.loadExample} value="" onChange={(e) => { const ex = exampleById(e.target.value); if (ex) { setText(pretty(ex.ir)); setDirty(true); } }}>
          <option value="">{copy.policies.loadExample}…</option>{EXAMPLES.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select>
        {parsed.ir && <button onClick={() => saveFile(`${(parsed.ir!.policy_id as string) ?? 'policy'}-v${cur.data?.version ?? 'draft'}.json`, text)}>{copy.policies.download}</button>}
        <button className="primary" disabled={!v?.valid || act.busy || (!dirty && !!cur.data)} onClick={save}>{copy.policies.save}</button></>}>
        <div className="hint" style={{ marginBottom: 8 }}>Each rule has an <strong>effect</strong> (permit or forbid), the <strong>action</strong> it covers, and <strong>conditions</strong> that must all be true. A matching forbid always wins; if no rule matches, the answer is deny. Edit the JSON below; it is checked as you type.</div>
        <textarea className="mono" aria-label="Policy IR (JSON)" rows={18} spellCheck={false} value={text} onChange={(e) => { setText(e.target.value); setDirty(true); }} />
        <div style={{ marginTop: 8 }} role="status">
          {parsed.err ? <div className="err">Not valid JSON: {parsed.err}</div> : validation.isFetching && !v ? <span className="muted">{copy.loading}</span> : v && (
            v.valid ? <div className="chip ok">{copy.policies.valid(parsed.ir?.rules?.length ?? 0, (v.checksum ?? '').slice(0, 12))}</div> : (
              <ul style={{ margin: 0, paddingLeft: 18 }}>{v.errors.map((e, i) => <li key={i} className="err"><code>{e.path}</code>: {e.message}</li>)}</ul>))}
          {v?.valid && v.warnings.length > 0 && <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{v.warnings.map((w, i) => <li key={i} className="hint"><code>{w.path}</code>: {w.message}</li>)}</ul>}
          {v?.valid && <div className="hint">Operations used: {v.ops_used.join(', ')} · {v.node_count} nodes · checksum <span className="mono">{v.checksum}</span></div>}
        </div>
      </Panel>
      <GroqDraft onUse={(ir) => { setText(pretty(ir)); setDirty(true); }} />
      {cur.data && !dirty && <Evaluate version={cur.data} />}
    </div>
  );
}

function GroqDraft({ onUse }: { onUse: (ir: Json) => void }) {
  const st = useApi(['provider'], () => api.getProviderStatus());
  const [desc, setDesc] = useState(''); const act = useAction(); const [res, setRes] = useState<{ ir: Json; valid: boolean; notice: string } | null>(null);
  if (!st.data?.groq.configured) return null;
  return (
    <Panel title={copy.policies.draft}>
      <div className="stack">
        <textarea rows={3} aria-label="Requirement description" placeholder="Describe the authorization requirement in plain language" value={desc} onChange={(e) => setDesc(e.target.value)} />
        <div className="row"><button disabled={act.busy || desc.trim().length < 10} onClick={async () => { const r = await act.run(() => api.draftPolicy({ description: desc })); if (r) setRes({ ir: r.candidate_ir as Json, valid: r.validation.valid, notice: r.notice }); }}>{act.busy ? copy.loading : copy.policies.draft}</button><span className="hint">{copy.groqNote}</span></div>
        <ErrorBanner error={act.error} />
        {res && <div className="stack"><div className="banner warn">{res.notice} {res.valid ? 'Validation passed.' : 'Validation failed; edit before saving.'}</div><JsonView value={res.ir} /><button onClick={() => onUse(res.ir)}>Load into editor</button></div>}
      </div>
    </Panel>
  );
}

function Evaluate({ version }: { version: PolicyVersion }) {
  const adapters = usePaged(['adapters-enabled'], (cursor) => api.listAdapters({ enabled: true, limit: 200, cursor, sort: 'name:asc' }));
  const init = useMemo(() => blankCase(version), [version]);
  const [state, setState] = useState(pretty(init.state)); const [action, setAction] = useState(pretty(init.action)); const [sel, setSel] = useState<string[]>([]);
  const [showAll, setShowAll] = useState(false); const act = useAction(); const [res, setRes] = useState<EvaluateResult | null>(null); const [parseErr, setParseErr] = useState<string | null>(null);
  const shown = adapters.items.filter((a) => showAll || a.category === 'reference' || a.category === 'external');
  const run = async () => {
    let s: Json, a: Json; try { s = JSON.parse(state); a = JSON.parse(action); setParseErr(null); } catch (e) { setParseErr((e as Error).message); return; }
    const r = await act.run(() => api.evaluateCase(version.id, { state: s, action: a, adapter_ids: sel })); if (r) setRes(r);
  };
  return (
    <Panel title={copy.policies.evaluate} actions={<button className="primary" disabled={act.busy} onClick={run}>{act.busy ? copy.loading : copy.policies.evaluate}</button>}>
      <div className="hint" style={{ marginBottom: 8 }}>Try one input by hand: edit the state (time, facts, history, approvals) and the requested action, pick implementations, and compare their decisions with the policy.</div>
      <div className="cols2">
        <Field label="State (JSON)"><textarea className="mono" rows={10} value={state} onChange={(e) => setState(e.target.value)} spellCheck={false} /></Field>
        <Field label="Action (JSON)"><textarea className="mono" rows={10} value={action} onChange={(e) => setAction(e.target.value)} spellCheck={false} /></Field>
      </div>
      <h3>Adapters</h3>
      <div className="row">{shown.map((a) => <label key={a.id} className="inline"><input type="checkbox" checked={sel.includes(a.id)} onChange={(e) => setSel(e.target.checked ? [...sel, a.id] : sel.filter((x) => x !== a.id))} />{a.name}</label>)}
        <label className="inline muted"><input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />show seeded-fault and equivalent adapters</label></div>
      {parseErr && <div className="err">JSON error: {parseErr}</div>}<ErrorBanner error={act.error} />
      {res && (
        <div className="stack" style={{ marginTop: 12 }}>
          <DataTable rows={[{ n: 'oracle', o: res.oracle.outcome, d: res.oracle.duration_us, diff: false, err: '' }, ...res.adapters.map((a) => ({ n: a.adapter_name, o: a.outcome, d: a.duration_us, diff: a.diverges, err: a.error_message ?? '' }))]} rowKey={(r) => r.n} cols={[
            { key: 'n', header: 'Implementation', render: (r) => r.n }, { key: 'o', header: 'Decision', render: (r) => <Outcome v={r.o} /> }, { key: 'x', header: 'Differs', render: (r) => <Differs v={r.diff} /> },
            { key: 'd', header: 'Time', num: true, render: (r) => fmtUs(r.d) }, { key: 'e', header: 'Error', render: (r) => r.err }]} />
          <h3>Oracle trace</h3>
          <TraceView trace={res.oracle.trace} />
        </div>)}
    </Panel>
  );
}

export function TraceView({ trace }: { trace: { decision: string; applicable_rules: Array<{ rule_id: string; effect: string }>; conditions: Array<{ rule_id: string; index: number; value: boolean }> } }) {
  const rules = [...new Set(trace.conditions.map((c) => c.rule_id))];
  const applicable = new Set(trace.applicable_rules.map((r) => r.rule_id));
  if (!rules.length) return <div className="muted">No rule matches this action type, so the default is Deny.</div>;
  return (
    <div className="tablewrap"><table><thead><tr><th>Rule</th><th>Applies</th><th>Conditions (in order)</th></tr></thead><tbody>
      {rules.map((r) => (<tr key={r}><td><code>{r}</code></td><td>{applicable.has(r) ? <span className="chip ok">yes</span> : <span className="muted">no</span>}</td>
        <td>{trace.conditions.filter((c) => c.rule_id === r).map((c) => <span key={c.index} className={`chip ${c.value ? 'allow' : 'deny'}`} style={{ marginRight: 4 }}>{c.index}: {c.value ? 'true' : 'false'}</span>)}</td></tr>))}
    </tbody></table></div>
  );
}
export { short };
