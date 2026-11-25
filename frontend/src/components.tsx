import { ReactNode, useEffect, useState } from 'react';
import { ApiError } from './api/http';
import { copy } from './copy';
import { pretty } from './util';

export function Outcome({ v }: { v: string | null | undefined }) {
  if (v === 'ALLOW') return <span className="chip allow">✓ Allow</span>;
  if (v === 'DENY') return <span className="chip deny">✕ Deny</span>;
  if (v === 'ERROR') return <span className="chip neutral">! Error</span>;
  return <span className="muted">—</span>;
}
export function Differs({ v }: { v: boolean }) { return v ? <span className="chip diverge">≠ Differs</span> : <span className="muted">—</span>; }
export function StatusChip({ s }: { s: string }) {
  const cls = s === 'completed' ? 'ok' : s === 'running' || s === 'queued' ? 'run' : s === 'failed' ? 'bad' : 'neutral';
  return <span className={`chip ${cls}`}>{copy.status[s] ?? s}</span>;
}
export function MetricState({ s }: { s: string }) { return <span className={`chip ${s === 'measured' ? 'ok' : 'neutral'}`}>{copy.metric[s] ?? s}</span>; }
export function Health({ h }: { h: string }) { return <span className={`chip ${h === 'healthy' ? 'ok' : h === 'degraded' ? 'diverge' : h === 'unreachable' ? 'bad' : 'neutral'}`}>{copy.adapters.health[h] ?? h}</span>; }

export function ErrorBanner({ error, onRetry }: { error: ApiError | Error | null | undefined; onRetry?: () => void }) {
  if (!error) return null;
  const details = error instanceof ApiError ? error.details : [];
  return (
    <div className="banner" role="alert">
      <div className="grow">{copy.requestFailed(error.message)}
        {details.length > 0 && <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>{details.slice(0, 8).map((d, i) => <li key={i} className="small"><code>{d.path}</code>: {d.issue}</li>)}</ul>}
      </div>
      {onRetry && <button onClick={onRetry}>{copy.retry}</button>}
    </div>
  );
}

export function Panel({ title, actions, children, bodyClass }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; bodyClass?: string }) {
  return (
    <section className="panel">
      {(title || actions) && <div className="head"><h2 className="grow">{title}</h2>{actions}</div>}
      <div className={`body ${bodyClass ?? ''}`}>{children}</div>
    </section>
  );
}

export interface Col<T> { key: string; header: ReactNode; render: (r: T) => ReactNode; sort?: string; num?: boolean; wrap?: boolean }
export function DataTable<T>({ cols, rows, rowKey, onRow, selected, empty, sort, onSort, loading, more, onMore, loadingMore }: {
  cols: Col<T>[]; rows: T[]; rowKey: (r: T) => string; onRow?: (r: T) => void; selected?: string | null; empty?: ReactNode;
  sort?: string; onSort?: (field: string) => void; loading?: boolean; more?: boolean; onMore?: () => void; loadingMore?: boolean;
}) {
  const [sf, sd] = (sort ?? '').split(':');
  return (
    <div>
      <div className="tablewrap">
        <table>
          <thead><tr>{cols.map((c) => (
            <th key={c.key} className={`${c.sort ? 'sortable' : ''} ${c.num ? 'num' : ''}`} onClick={c.sort && onSort ? () => onSort(c.sort!) : undefined}
              aria-sort={c.sort && sf === c.sort ? (sd === 'desc' ? 'descending' : 'ascending') : undefined}>
              {c.header}{c.sort && sf === c.sort ? (sd === 'desc' ? ' ↓' : ' ↑') : ''}</th>))}</tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={rowKey(r)} className={`${onRow ? 'clickable' : ''} ${selected === rowKey(r) ? 'selected' : ''}`} onClick={onRow ? () => onRow(r) : undefined}
                tabIndex={onRow ? 0 : undefined} onKeyDown={onRow ? (e) => { if (e.key === 'Enter') onRow(r); } : undefined}>
                {cols.map((c) => <td key={c.key} className={`${c.num ? 'num' : ''} ${c.wrap ? 'wrap' : ''}`}>{c.render(r)}</td>)}
              </tr>))}
          </tbody>
        </table>
        {!rows.length && <div className="empty">{loading ? copy.loading : empty ?? '—'}</div>}
      </div>
      {more && <div style={{ marginTop: 8 }}><button onClick={onMore} disabled={loadingMore}>{loadingMore ? copy.loading : 'Load more'}</button></div>}
    </div>
  );
}

export function JsonView({ value, label }: { value: unknown; label?: string }) {
  const [done, setDone] = useState(false);
  const text = typeof value === 'string' ? value : pretty(value);
  return (
    <div className="jsonview">
      <button className="small copy" aria-label={`Copy ${label ?? 'JSON'}`} onClick={() => { void navigator.clipboard?.writeText(text); setDone(true); setTimeout(() => setDone(false), 1200); }}>{done ? 'Copied' : 'Copy'}</button>
      <pre className="code mono">{text}</pre>
    </div>
  );
}

export function Drawer({ title, onClose, children }: { title: ReactNode; onClose: () => void; children: ReactNode }) {
  useEffect(() => { const f = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); }; window.addEventListener('keydown', f); return () => window.removeEventListener('keydown', f); }, [onClose]);
  return (
    <aside className="drawer" role="dialog" aria-label="Details">
      <div className="head"><h2 className="grow" style={{ margin: 0 }}>{title}</h2><button onClick={onClose} aria-label="Close panel">Close</button></div>
      <div className="body">{children}</div>
    </aside>
  );
}

export function Confirm({ title, body, confirmLabel, onConfirm, onCancel }: { title: string; body: ReactNode; confirmLabel: string; onConfirm: () => void; onCancel: () => void }) {
  return (
    <div className="modal-backdrop" role="presentation">
      <div className="modal" role="alertdialog" aria-label={title}>
        <h2 style={{ margin: 0 }}>{title}</h2><div>{body}</div>
        <div className="row" style={{ justifyContent: 'flex-end' }}><button onClick={onCancel}>Cancel</button><button className="danger" onClick={onConfirm}>{confirmLabel}</button></div>
      </div>
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{hint && <span className="hint">{hint}</span>}</label>;
}
export function Tabs({ tabs, value, onChange }: { tabs: string[]; value: string; onChange: (t: string) => void }) {
  return <div className="tabs" role="tablist">{tabs.map((t) => <button key={t} role="tab" aria-selected={t === value} className={t === value ? 'active' : ''} onClick={() => onChange(t)}>{t}</button>)}</div>;
}
export function Kv({ rows }: { rows: Array<[string, ReactNode]> }) {
  return <dl className="kv">{rows.map(([k, v]) => <><dt key={`k${k}`}>{k}</dt><dd key={`v${k}`}>{v}</dd></>)}</dl>;
}
export function Loading() { return <div className="empty">{copy.loading}</div>; }
