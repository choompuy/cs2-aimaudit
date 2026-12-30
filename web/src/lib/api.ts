interface ApiBootstrap {
  token: string
}

import type { MatchRank } from '../components/PlayerIdentity'

export interface LibraryMatch {
  key: string
  demo_id: string | null
  provider: string | null
  match_id: string | null
  map: string | null
  mode: string | null
  kind?: string
  played_at: string | null
  score: [number, number] | null
  result: string | null
  demo_state: string
  missing: boolean
  has_stats: boolean
  rank?: MatchRank | null
  faceit?: { level: number | null; elo: number | null } | null
  page_url?: string | null
  account?: string | null
  line?: {
    kills: number | null
    deaths: number | null
    assists: number | null
    kd: number | null
    adr: number | null
    hs_pct: number | null
    kast: number | null
    rating?: number | null
  } | null
}

export interface LibraryResponse {
  matches: LibraryMatch[]
  count: number
  signature: string
  rank_images?: Record<number, string>
  faceit_icons?: Record<number, string>
  ranks_pending?: boolean
  benchmarks?: { metrics?: Record<string, { best: 'high' | 'low'; bands: [number, number, number] }> }
}

export interface DashboardBundle {
  player: string | null
  counts: { matches: number; rounds: number; duels: number; pending?: number; missing?: number }
  /** the same selection on the previous period window */
  counts_previous?: { matches: number; rounds: number; duels: number } | null
  summary?: {
    n: number
    rounds: number
    cur: Record<string, number | null>
    delta: Record<string, number | null>
    delta_info: { w: number; mode: string } | null
  } | null
  matches?: Array<Record<string, unknown>>
  /** the matches of the map blocks: the last N of every map */
  map_matches?: Array<Record<string, unknown>>
  /** what the numbers are counted from */
  scope?: { kinds: string[]; last_n: number | null; from: string | null; to: string | null }
  more?: { form?: { w: number; l: number; t: number } }
  players?: Record<string, string>
  unsupported_filters?: string[]
  filter_options?: {
    maps: string[]
    kinds?: Array<{ id: string; count: number }>
    weapons: string[]
    weapon_icons?: Record<string, [string, number, number]>
    classes: string[]
    weapon_classes?: Record<string, string>
  }
  data?: Record<string, unknown>
  by_map?: Array<{ map: string; n: number; kd: number | null; adr: number | null; win_rate: number | null }>
  trends?: Partial<
    Record<
      'rating' | 'kd' | 'adr' | 'kast' | 'win_rate',
      Array<{
        i: number
        value: number | null
        roll: number | null
        map: string
        date: string
        result: string
        score: [number, number] | null
        demo_id: string
      }>
    >
  >
  benchmarks?: {
    version: number
    metrics: Record<string, { best: 'high' | 'low'; bands: [number, number, number] }>
  }
  localized?: {
    lang: string
    insights: Array<{
      kind: string
      text: string
      hint_text: string
      low?: boolean
      low_n_text?: string
      sample_n?: string
      chart?: [string | null, string | null]
    }>
    focus: { text: string; hint_text: string; chart?: [string | null, string | null] } | null
  }
}

let apiToken: string | null = null

export async function apiImage(path: string, signal: AbortSignal): Promise<Blob> {
  if (!apiToken) throw new ApiError(401, 'Local API session is not initialized')
  const response = await fetch(path, { signal, credentials: 'same-origin', headers: { 'X-AimAudit-Token': apiToken } })
  if (!response.ok) throw new ApiError(response.status, 'Image unavailable')
  return response.blob()
}

class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

export async function bootstrapApi(): Promise<void> {
  const response = await fetch('/api/session', {
    credentials: 'same-origin',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) throw new ApiError(response.status, 'Local API session could not be established')
  const payload = (await response.json()) as ApiBootstrap
  if (!payload.token) throw new ApiError(500, 'Local API did not provide a session token')
  apiToken = payload.token
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!apiToken) throw new ApiError(401, 'Local API session is not initialized')
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  headers.set('X-AimAudit-Token', apiToken)
  const response = await fetch(path, { ...init, headers, credentials: 'same-origin' })
  if (!response.ok) {
    let message = `API request failed (${response.status})`
    try {
      const body = (await response.json()) as { message?: string; detail?: string }
      message = body.message ?? body.detail ?? message
    } catch {
      // Keep the status-based message for non-JSON errors.
    }
    throw new ApiError(response.status, message)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}
