import { createContext, createElement, useContext, useMemo, type ReactNode } from 'react'
import { create } from 'zustand'

const EMPTY = new Set(['', 'all', 'All'])

export interface FilterParamsApi {
  params: URLSearchParams
  commit: (edit: (next: URLSearchParams) => void) => void
  set: (key: string, value: string) => void
  setMany: (key: string, values: string[]) => void
  count: (keys: string[]) => number
}

/** Query-string-shaped filter state persisted to localStorage, shared by every page that uses it. */
function createFilterStore(storageKey: string) {
  const read = () => {
    try {
      return window.localStorage.getItem(storageKey) ?? ''
    } catch {
      return ''
    }
  }
  return create<{ query: string; setQuery: (query: string) => void }>((set) => ({
    query: read(),
    setQuery: (query) => {
      set({ query })
      try {
        window.localStorage.setItem(storageKey, query)
      } catch {
        // Storage may be disabled; the current page remains fully usable.
      }
    },
  }))
}

const dashboardFilters = createFilterStore('cs2-aimaudit:filters')
const matchFilters = createFilterStore('cs2-aimaudit:match-filters')

function useFilterApi(store: ReturnType<typeof createFilterStore>): FilterParamsApi {
  const query = store((state) => state.query)
  const setQuery = store((state) => state.setQuery)
  return useMemo(() => {
    const params = new URLSearchParams(query)
    const commit = (edit: (next: URLSearchParams) => void) => {
      const next = new URLSearchParams(query)
      edit(next)
      setQuery(next.toString())
    }
    return {
      params,
      commit,
      set: (key, value) =>
        commit((next) => {
          if (EMPTY.has(value)) next.delete(key)
          else next.set(key, value)
        }),
      setMany: (key, values) =>
        commit((next) => {
          next.delete(key)
          values.forEach((value) => next.append(key, value))
        }),
      count: (keys) => keys.filter((key) => params.has(key) && !EMPTY.has(params.get(key) ?? '')).length,
    }
  }, [query, setQuery])
}

/** The dashboard pages' shared filters: period, maps, weapons, side and the rest. */
export function useDashboardFilterParams(): FilterParamsApi {
  return useFilterApi(dashboardFilters)
}

/** The match page's own filters: side, round range, weapons, results. */
export function useMatchFilterParams(): FilterParamsApi {
  return useFilterApi(matchFilters)
}

const FilterParamsContext = createContext<FilterParamsApi | null>(null)

/** Scopes the generic filter fields (CheckList, WeaponClassList, …) to another param set. */
export function FilterParamsProvider({ api, children }: { api: FilterParamsApi; children: ReactNode }) {
  return createElement(FilterParamsContext.Provider, { value: api }, children)
}

/** Filter state for the current page: the match page's inside FilterParamsProvider, the dashboard's elsewhere. */
export function useFilterParams(): FilterParamsApi {
  return useContext(FilterParamsContext) ?? useDashboardFilterParams()
}

/** The selected options of a <select multiple>. */
export const selectedValues = (select: HTMLSelectElement) => Array.from(select.selectedOptions, (option) => option.value)

/** Drop a stale `player` override: the sidebar account owns player selection now. */
export function clearDashboardPlayerParam() {
  const next = new URLSearchParams(dashboardFilters.getState().query)
  if (!next.has('player')) return
  next.delete('player')
  dashboardFilters.getState().setQuery(next.toString())
}

/** Dashboard query string: defaults to the last 30 matches when no period is set. */
export function dashboardFilterKey(params: URLSearchParams): string {
  const next = new URLSearchParams(params)
  if (!next.has('period')) {
    next.set('period', 'last_n')
    next.set('last_n', '30')
  } else if (next.get('period') === 'last_n' && !next.has('last_n')) {
    next.set('last_n', '30')
  }
  return next.toString()
}
