import { useEffect, useRef } from 'react'
import { api } from '../lib/api'

/** Starts the server's summary recompute while the bundle lists pending matches.
 * Progress shows in the global JobTray; it also refreshes the Dashboard on finish. */
export function PendingStats({ pending, filterKey }: { pending: number; filterKey: string }) {
  const asked = useRef<string | null>(null)

  useEffect(() => {
    if (!pending || asked.current === filterKey) return
    asked.current = filterKey
    api<{ job_id: string | null }>(`/api/dashboard/recompute?${filterKey}`, { method: 'POST' }).catch(() => undefined)
  }, [pending, filterKey])

  return null
}
