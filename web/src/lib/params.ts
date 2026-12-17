import { useSearchParams } from 'react-router-dom'

const EMPTY = new Set(['', 'all', 'All'])

/** URL-backed filter state: one value or a list per key; defaults are dropped from the URL. */
export function useFilterParams() {
  const [params, setParams] = useSearchParams()
  const commit = (edit: (next: URLSearchParams) => void) => {
    const next = new URLSearchParams(params)
    edit(next)
    setParams(next, { replace: true })
  }
  return {
    params,
    commit,
    set: (key: string, value: string) =>
      commit((next) => {
        if (EMPTY.has(value)) next.delete(key)
        else next.set(key, value)
      }),
    setMany: (key: string, values: string[]) =>
      commit((next) => {
        next.delete(key)
        values.forEach((value) => next.append(key, value))
      }),
    count: (keys: string[]) => keys.filter((key) => params.has(key) && !EMPTY.has(params.get(key) ?? '')).length,
  }
}

/** The selected options of a <select multiple>. */
export const selectedValues = (select: HTMLSelectElement) => Array.from(select.selectedOptions, (option) => option.value)

/** Dashboard query string: defaults to the last 10 matches when no period is set. */
export function dashboardFilterKey(params: URLSearchParams): string {
  const next = new URLSearchParams(params)
  if (!next.has('period')) {
    next.set('period', 'last_n')
    next.set('last_n', '10')
  } else if (next.get('period') === 'last_n' && !next.has('last_n')) {
    next.set('last_n', '10')
  }
  return next.toString()
}
