import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api } from './api'

/** The bundle every analytics page reads; they share one cache entry per filter set. */
export function useDashboardBundle<T>(filterKey: string, language: string) {
  return useQuery({
    queryKey: ['dashboard', 'bundle', filterKey, language],
    queryFn: () => api<T>(`/api/dashboard/bundle?${filterKey}&lang=${language}`),
    // imports and recomputes invalidate it
    staleTime: 60_000,
    gcTime: 5 * 60_000,
    // keep the old numbers on screen while a new filter loads
    placeholderData: keepPreviousData,
  })
}
