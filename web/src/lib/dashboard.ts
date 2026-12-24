import { useQuery, type QueryKey } from '@tanstack/react-query'
import { api } from './api'

const SUMMARY_TRENDS = ['rating', 'kd', 'adr', 'kast', 'win_rate']

/** The per-match series each page draws: it asks the server for these and nothing more. */
export const PAGE_TRENDS: Record<string, string[]> = {
  overview: [...SUMMARY_TRENDS, 'hs_pct', 'accuracy', 'first_acc', 'aim_err', 'open_win_pct'],
  aim: ['aim_err', 'first_acc', 'accuracy', 'onhead', 'cs_pct'],
  progress: SUMMARY_TRENDS,
}

/** True when a cached bundle was requested with the same `trends` and `matches` parts. */
export function sameSlice(key: QueryKey | undefined, trends: string, matches: boolean): boolean {
  return key !== undefined && key[4] === trends && key[5] === matches
}

/** The bundle behind the analytics pages: the same cached computation on the server, a slice per page. */
export function useDashboardBundle<T>(filterKey: string, language: string, page: string) {
  const trends = (PAGE_TRENDS[page] ?? []).join(',')
  const matches = page === 'progress' || page === 'overview' || page === 'maps'
  return useQuery({
    queryKey: ['dashboard', 'bundle', filterKey, language, trends, matches],
    queryFn: () => api<T>(`/api/dashboard/bundle?${filterKey}&lang=${language}&trends=${trends}&matches=${matches}`),
    // imports and recomputes invalidate it
    staleTime: 60_000,
    gcTime: 5 * 60_000,
    // keep the old numbers on screen while a new filter loads - but only a bundle of
    // the same slice: another page's bundle lacks the series / matches this page reads
    placeholderData: (previous, previousQuery) => (sameSlice(previousQuery?.queryKey, trends, matches) ? previous : undefined),
  })
}
