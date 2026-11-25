import type { Error as ErrorBody } from './types';

let base = (import.meta.env.VITE_API_BASE as string | undefined) ?? '';
export function setApiBase(b: string) { base = b; }

export class ApiError extends Error {
  code: string; status: number; details: Array<{ path: string; issue: string }>;
  constructor(status: number, body?: ErrorBody) {
    super(body?.error?.message ?? `Request failed (HTTP ${status})`);
    this.code = body?.error?.code ?? 'unknown'; this.status = status; this.details = body?.error?.details ?? [];
  }
}

interface Opts { path?: Record<string, string>; query?: Record<string, unknown>; body?: unknown }

export async function call<T>(method: string, template: string, opts: Opts): Promise<T> {
  let path = template;
  for (const [k, v] of Object.entries(opts.path ?? {})) path = path.replace(`{${k}}`, encodeURIComponent(v));
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(opts.query ?? {})) if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
  const url = `${base}/api/v1${path}${qs.toString() ? `?${qs}` : ''}`;
  const init: RequestInit = { method, headers: {} };
  if (opts.body !== undefined) { (init.headers as Record<string, string>)['content-type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
  let res: Response;
  try { res = await fetch(url, init); } catch { throw new ApiError(0, { error: { code: 'internal_error', message: 'Cannot reach the AXIOM server.', details: [] } } as ErrorBody); }
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get('content-type') ?? '';
  if (!res.ok) {
    let body: ErrorBody | undefined; try { body = await res.json(); } catch { /* not JSON */ }
    throw new ApiError(res.status, body);
  }
  if (ct.includes('application/json')) return (await res.json()) as T;
  return (await res.blob()) as T;
}

export function downloadUrl(reportId: string): string { return `${base}/api/v1/reports/${encodeURIComponent(reportId)}/download`; }
