import { useState } from 'react';
import { api } from '../api/client';
import type { Adapter, AdapterCheckResult } from '../api/types';
import { Confirm, DataTable, ErrorBanner, Field, Health, JsonView, Kv, Panel } from '../components';
import { copy } from '../copy';
import { useAction, useApi, usePaged, useSort } from '../hooks';
import { fmtTime } from '../util';
import Page from './Layout';

export default function Adapters() {
  const [kind, setKind] = useState(''); const [cat, setCat] = useState(''); const [en, setEn] = useState(''); const { sort, toggle } = useSort('name:asc');
  const list = usePaged(['adapters', kind, cat, en, sort], (cursor) => api.listAdapters({ kind: kind || undefined, category: cat || undefined, enabled: en === '' ? undefined : en === 'true', sort, limit: 100, cursor }));
  const [sel, setSel] = useState<string | null>(null); const [showReg, setShowReg] = useState(false);
  const external = useApi(['adapters-ext-count'], () => api.listAdapters({ category: 'external', limit: 1 }));
  return (
    <Page title={copy.adapters.title} lede={copy.lede.adapters} actions={<button className="primary" onClick={() => setShowReg((s) => !s)}>{copy.adapters.register}</button>}>
      {showReg && <Register onDone={(a) => { setShowReg(false); setSel(a.id); }} />}
      <div className="row">
        <label className="inline">Kind <select value={kind} onChange={(e) => setKind(e.target.value)}><option value="">All</option><option value="builtin">Built-in</option><option value="http">HTTP</option><option value="process">Process</option></select></label>
        <label className="inline">Category <select value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All</option>{Object.entries(copy.adapters.category).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="inline">Enabled <select value={en} onChange={(e) => setEn(e.target.value)}><option value="">All</option><option value="true">Enabled</option><option value="false">Disabled</option></select></label>
      </div>
      {external.data && external.data.items.length === 0 && (
        <div className="banner info"><div className="grow"><strong>{copy.adapters.empty}</strong> The built-in implementations below are ready to use. To test your own system, run a small adapter next to it (for Open Policy Agent: <code>python adapters_example/opa_adapter.py --port 9200</code>) and register its URL with “Register adapter”.</div></div>)}
      <ErrorBanner error={list.error} onRetry={() => list.refetch()} />
      <div className={sel ? 'cols2' : ''}>
        <DataTable rows={list.items} rowKey={(a) => a.id} sort={sort} onSort={toggle} loading={list.loading} more={list.more} onMore={() => list.loadMore()} loadingMore={list.loadingMore} onRow={(a) => setSel(a.id)} selected={sel} cols={[
          { key: 'n', header: 'Name', sort: 'name', render: (a) => a.name }, { key: 'v', header: 'Version', render: (a) => a.version }, { key: 'k', header: 'Kind', render: (a) => a.kind },
          { key: 'c', header: 'Category', render: (a) => copy.adapters.category[a.category] }, { key: 'h', header: 'Health', sort: 'health', render: (a) => <Health h={a.health} /> },
          { key: 'e', header: 'Enabled', render: (a) => (a.enabled ? 'yes' : 'no') }, { key: 'l', header: 'Last check', render: (a) => fmtTime(a.last_check_at) }]} />
        {sel && <Details id={sel} onClose={() => setSel(null)} />}
      </div>
    </Page>
  );
}

function Details({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useApi(['adapter', id], () => api.getAdapter(id)); const act = useAction(); const [res, setRes] = useState<AdapterCheckResult | null>(null); const [del, setDel] = useState(false);
  const inval: unknown[][] = [['adapter', id], ['adapters'], ['adapters-enabled'], ['overview']];
  const a = q.data as Adapter | undefined; if (!a) return <ErrorBanner error={q.error as Error | null} />;
  return (
    <Panel title={a.name} actions={<button onClick={onClose} aria-label="Close details">Close</button>}>
      <div className="row" style={{ marginBottom: 8 }}>
        <button disabled={act.busy} onClick={async () => { const r = await act.run(() => api.checkAdapter(id), inval); if (r) setRes(r); }}>{act.busy ? copy.loading : copy.adapters.test}</button>
        <button disabled={act.busy} onClick={() => act.run(() => api.updateAdapter(id, { enabled: !a.enabled }), inval)}>{a.enabled ? copy.adapters.disable : copy.adapters.enable}</button>
        <button className="danger" disabled={act.busy || a.kind === 'builtin'} title={a.kind === 'builtin' ? 'Built-in adapters cannot be removed; disable them instead.' : undefined} onClick={() => setDel(true)}>{copy.adapters.remove}</button></div>
      <ErrorBanner error={act.error} />
      {del && <Confirm title={copy.adapters.remove} confirmLabel="Remove" body={`Remove ${a.name}? Adapters referenced by experiments cannot be removed.`} onCancel={() => setDel(false)}
        onConfirm={async () => { setDel(false); const r = await act.run(async () => { await api.deleteAdapter(id); return true; }, inval); if (r) onClose(); }} />}
      <Kv rows={[['Kind', a.kind], ['Category', copy.adapters.category[a.category]], ['Version', a.version], ['Health', <Health key="h" h={a.health} />], ['Enabled', a.enabled ? 'yes' : 'no'], ['Description', a.description || '—'],
        ['Endpoint / command', a.config.endpoint ?? (a.config.command ? <code key="c">{a.config.command.join(' ')}</code> : '—')], ['Token variable', a.config.auth_env_var ?? '—'], ['Timeout', a.config.timeout_ms ? `${a.config.timeout_ms} ms` : 'default']]} />
      {a.capabilities && <><h3>Capabilities (manifest)</h3><Kv rows={[['IR versions', a.capabilities.ir_versions.join(', ')], ['Unsupported operations', a.capabilities.unsupported_ops.join(', ') || 'none'], ['Deterministic', a.capabilities.deterministic ? 'yes' : 'no'],
        ['Side effects', a.capabilities.side_effects], ['Policy binding', a.capabilities.policy_binding]]} /></>}
      {res && (
        <><h3>Last check</h3>
          <Kv rows={[['Reachable', res.reachable ? 'yes' : 'no'], ['Manifest valid', res.manifest_valid ? 'yes' : 'no'], ['Conformance', `${res.conformance.passed} of ${res.conformance.total} vectors`], ['Duration', `${res.duration_ms} ms`], ['Error', res.error ?? '—']]} />
          {res.conformance.failures.length > 0 && <DataTable rows={res.conformance.failures} rowKey={(f) => f.vector_id} cols={[{ key: 'v', header: 'Vector', render: (f) => f.vector_id }, { key: 'e', header: 'Expected', render: (f) => f.expected }, { key: 'g', header: 'Got', render: (f) => f.got }]} />}</>)}
    </Panel>
  );
}

function Register({ onDone }: { onDone: (a: Adapter) => void }) {
  const act = useAction(); const [kind, setKind] = useState<'http' | 'process'>('http'); const [name, setName] = useState(''); const [endpoint, setEndpoint] = useState('http://127.0.0.1:9100');
  const [command, setCommand] = useState('python example_adapter.py --transport stdio'); const [token, setToken] = useState(''); const [timeout, setTimeoutMs] = useState(2000); const [ack, setAck] = useState(false); const [desc, setDesc] = useState('');
  const submit = async () => {
    const cfg = kind === 'http' ? { endpoint, auth_env_var: token || undefined, timeout_ms: timeout } : { command: command.trim().split(/\s+/), auth_env_var: token || undefined, timeout_ms: timeout };
    const a = await act.run(() => api.registerAdapter({ name, kind, description: desc || undefined, config: cfg, acknowledge_external_side_effects: ack }), [['adapters'], ['adapters-enabled'], ['adapters-ext-count'], ['overview']]);
    if (a) onDone(a);
  };
  return (
    <Panel title={copy.adapters.register}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
        <div className="cols3">
          <Field label="Name" hint="Lower case letters, digits, . _ -"><input value={name} onChange={(e) => setName(e.target.value)} pattern="[a-z0-9][a-z0-9_.\-]{0,63}" required /></Field>
          <Field label="Kind"><select value={kind} onChange={(e) => setKind(e.target.value as 'http' | 'process')}><option value="http">HTTP</option><option value="process">Process</option></select></Field>
          <Field label="Timeout (ms)"><input type="number" min={100} max={10000} value={timeout} onChange={(e) => setTimeoutMs(+e.target.value)} /></Field>
        </div>
        {kind === 'http' ? <Field label="Endpoint" hint="Host must be loopback or listed in AXIOM_ADAPTER_ALLOWED_HOSTS."><input className="mono" value={endpoint} onChange={(e) => setEndpoint(e.target.value)} required /></Field>
          : <Field label="Command" hint="Run without a shell from adapters_example/. Whitespace separates arguments."><input className="mono" value={command} onChange={(e) => setCommand(e.target.value)} required /></Field>}
        <div className="cols2"><Field label="Token variable name" hint={copy.adapters.tokenHelp}><input className="mono" value={token} onChange={(e) => setToken(e.target.value)} pattern="[A-Z][A-Z0-9_]{0,63}" placeholder="optional" /></Field>
          <Field label="Description"><input value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={500} /></Field></div>
        <label className="inline"><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />{copy.experiments.sideEffects}</label>
        <ErrorBanner error={act.error} /><div className="row"><button className="primary" disabled={act.busy}>{act.busy ? copy.loading : copy.adapters.register}</button><span className="hint">The manifest is fetched on registration. Run “Test connection” afterwards to check conformance.</span></div>
      </form>
    </Panel>
  );
}
export { JsonView };
