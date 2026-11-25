import { useCallback, useEffect, useState, useSyncExternalStore } from 'react';
import { useInfiniteQuery, useQuery, useQueryClient, type Query } from '@tanstack/react-query';
import { ApiError } from './api/http';

export type Page<T> = { items: T[]; next_cursor: string | null };

export function usePaged<T>(key: unknown[], fetcher: (cursor?: string) => Promise<Page<T>>, enabled = true, refetchInterval?: number | false) {
  const q = useInfiniteQuery({
    queryKey: key, queryFn: ({ pageParam }) => fetcher(pageParam), initialPageParam: undefined as string | undefined,
    getNextPageParam: (last: Page<T>) => last.next_cursor ?? undefined, enabled, refetchInterval,
  });
  const items = q.data?.pages.flatMap((p) => p.items) ?? [];
  return { items, loading: q.isLoading, error: q.error as ApiError | null, more: q.hasNextPage, loadMore: () => q.fetchNextPage(), loadingMore: q.isFetchingNextPage, refetch: q.refetch };
}

/** keep: when only the trailing parts of the key change (e.g. a run's status), keep showing the previous data until the new
 *  answer arrives, so the page does not flash back to "Loading". Never carried over to a different resource or id. */
export function useApi<T>(key: unknown[], fn: () => Promise<T>, opts?: { enabled?: boolean; poll?: (d: T | undefined) => number | false; keep?: boolean }) {
  const sameResource = (prev: T | undefined, prevQuery: Query<T, Error, T, unknown[]> | undefined): T | undefined =>
    prevQuery && prevQuery.queryKey[0] === key[0] && prevQuery.queryKey[1] === key[1] ? prev : undefined;
  return useQuery<T, Error, T, unknown[]>({ queryKey: key, queryFn: fn, enabled: opts?.enabled ?? true,
    refetchInterval: opts?.poll ? (q) => opts.poll!(q.state.data) : false, // cast: TanStack wraps T in NonFunctionGuard<T>, which a generic T cannot satisfy; the function itself is correctly typed above
    placeholderData: (opts?.keep ? sameResource : undefined) as never });
}

/** Wraps a mutating call: busy flag, last error, and cache invalidation. */
export function useAction() {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false); const [error, setError] = useState<ApiError | null>(null);
  const run = useCallback(async <T,>(fn: () => Promise<T>, invalidate: unknown[][] = []): Promise<T | undefined> => {
    setBusy(true); setError(null);
    try { const r = await fn(); await Promise.all(invalidate.map((k) => qc.invalidateQueries({ queryKey: k }))); return r; }
    catch (e) { setError(e instanceof ApiError ? e : new ApiError(0)); return undefined; }
    finally { setBusy(false); }
  }, [qc]);
  return { run, busy, error, clear: () => setError(null) };
}

export function useDebounced<T>(v: T, ms = 400): T {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

export function useSort(initial: string) {
  const [sort, setSort] = useState(initial);
  const toggle = (field: string) => setSort((s) => { const [f, d] = s.split(':'); return f === field ? `${field}:${d === 'asc' ? 'desc' : 'asc'}` : `${field}:asc`; });
  return { sort, toggle, setSort };
}

// One shared theme for every component (sidebar toggle and Settings stay in sync). Light by default.
type Theme = 'dark' | 'light';
const themeListeners = new Set<() => void>();
let currentTheme: Theme = (typeof localStorage !== 'undefined' && (localStorage.getItem('axiom.theme') as Theme)) || 'light';
function applyTheme(t: Theme) { currentTheme = t; document.documentElement.dataset.theme = t; localStorage.setItem('axiom.theme', t); themeListeners.forEach((f) => f()); }
export function useTheme() {
  const theme = useSyncExternalStore((cb) => { themeListeners.add(cb); return () => themeListeners.delete(cb); }, () => currentTheme);
  useEffect(() => { document.documentElement.dataset.theme = theme; }, [theme]);
  return { theme, setTheme: applyTheme };
}

/** A boolean remembered in localStorage (for example, whether the introduction is collapsed). */
export function useStoredFlag(key: string, initial: boolean): [boolean, (v: boolean) => void] {
  const [v, setV] = useState<boolean>(() => { const s = localStorage.getItem(key); return s === null ? initial : s === '1'; });
  return [v, (x: boolean) => { setV(x); localStorage.setItem(key, x ? '1' : '0'); }];
}
