import type { PolicyVersion } from './api/types';

export type Json = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

export function fmtTime(s: string | null | undefined): string {
  if (!s) return '—';
  const d = new Date(s); if (isNaN(d.getTime())) return s;
  return d.toISOString().replace('T', ' ').slice(0, 19) + 'Z';
}
export function fmtMs(ms: number): string { return ms < 1000 ? `${ms} ms` : ms < 60000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.floor(ms / 60000)} min ${Math.round((ms % 60000) / 1000)} s`; }
export function fmtUs(us: number | null | undefined): string { return us == null ? '—' : us < 1000 ? `${us} µs` : `${(us / 1000).toFixed(1)} ms`; }
export function pct(x: number | null | undefined, digits = 1): string { return x == null ? '—' : `${(x * 100).toFixed(digits)}%`; }
export function short(id: string): string { return id.slice(0, 8); }
export function pretty(o: unknown): string { return JSON.stringify(o, null, 2); }

export function exprToText(n: Json | undefined): string {
  if (!n) return '';
  const a = (i: number) => exprToText(n.args?.[i]);
  switch (n.op) {
    case 'lit': return JSON.stringify(n.value);
    case 'const': return n.name;
    case 'ref': return n.path;
    case 'present': return `present(${n.path})`;
    case 'add': return `(${(n.args as Json[]).map(exprToText).join(' + ')})`;
    case 'sub': return `(${a(0)} − ${a(1)})`;
    case 'neg': return `−${a(0)}`;
    case 'eq': return `${a(0)} = ${a(1)}`; case 'ne': return `${a(0)} ≠ ${a(1)}`;
    case 'lt': return `${a(0)} < ${a(1)}`; case 'le': return `${a(0)} ≤ ${a(1)}`; case 'gt': return `${a(0)} > ${a(1)}`; case 'ge': return `${a(0)} ≥ ${a(1)}`;
    case 'and': return (n.args as Json[]).map(exprToText).map((s) => `(${s})`).join(' and ');
    case 'or': return (n.args as Json[]).map(exprToText).map((s) => `(${s})`).join(' or ');
    case 'not': return `not (${a(0)})`;
    case 'sum': return `sum(event.${n.field} where ${exprToText(n.where)})`;
    case 'count': return `count(events where ${exprToText(n.where)})`;
    case 'exists': return `exists(event where ${exprToText(n.where)})`;
    case 'seq': return `seq(${exprToText(n.first)} → ${exprToText(n.then)})`;
    case 'approval_valid': return `approval_valid(${n.kind}, bound to ${(n.bind as string[]).join('+') || 'nothing'})`;
    default: return String(n.op);
  }
}

function defaultFor(f: Json): unknown {
  switch (f.type) { case 'bool': return false; case 'int': return Math.min(Math.max(0, f.min ?? 0), f.max ?? 0); case 'enum': return f.values[0]; default: return ''; }
}
export function blankCase(v: PolicyVersion): { state: Json; action: Json } {
  const ir = v.ir as Json; const s = ir.schema as Json; const facts: Json = {}; const params: Json = {};
  for (const [k, f] of Object.entries<Json>(s.facts)) if (!f.optional) facts[k] = defaultFor(f);
  for (const [k, f] of Object.entries<Json>(s.params)) if (!f.optional) params[k] = defaultFor(f);
  return { state: { now: 1000000, facts, history: [], approvals: [] }, action: { type: ir.rules[0].action, subject: 'subject-1', resource: 'resource-1', params } };
}

export const NEW_POLICY_TEMPLATE = {
  ir_version: '1.0', policy_id: 'example-policy', name: 'Example policy', description: 'Members may read up to level 2.',
  constants: { max_level: 2 },
  schema: { params: { level: { type: 'int', min: 0, max: 3 } }, facts: { member: { type: 'bool' } }, event_fields: {} },
  rules: [{ id: 'R1', effect: 'permit', action: 'read', conditions: [
    { op: 'eq', args: [{ op: 'ref', path: 'state.facts.member' }, { op: 'lit', value: true }] },
    { op: 'le', args: [{ op: 'ref', path: 'action.params.level' }, { op: 'const', name: 'max_level' }] }] }],
};

export function saveFile(name: string, text: string, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement('a'); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
