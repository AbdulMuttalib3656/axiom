import { useCallback, useEffect, useState } from 'react';
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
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

export function useApi<T>(key: unknown[], fn: () => Promise<T>, opts?: { enabled?: boolean; poll?: (d: T | undefined) => number | false }) {
  return useQuery({ queryKey: key, queryFn: fn, enabled: opts?.enabled ?? true, refetchInterval: opts?.poll ? (q) => opts.poll!(q.state.data as T | undefined) : false });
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

export function useTheme() {
  const [theme, setTheme] = useState<'dark' | 'light'>(() => (localStorage.getItem('axiom.theme') as 'dark' | 'light') || 'dark');
  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('axiom.theme', theme); }, [theme]);
  return { theme, setTheme };
}
