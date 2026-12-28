import { type TablePayload } from '../../components/DataTable'

export type Row = Record<string, unknown>

export interface TeamPart {
  team: string
  name: string
  rows: number[]
  kinds?: Record<string, number>
}

export type PartsTable = TablePayload & { parts: TeamPart[] }

export interface RosterPlayer {
  sid: string
  name: string
  /** the side the team started on; it names the team for the whole match */
  team: string
  /** the user's own account */
  me: boolean
}

/** What one side did in a duel. Times are from the moment the opponent came into view. */
export interface DuelSide {
  reaction_ms: number | null
  damage_ms: number | null
  aim_err: number | null
  speed: number | null
  stop: string | null
  counter_strafe: boolean | null
  shots: number
  hits: number
  damage: number
}

export interface Duel {
  round: number
  tick: number
  result: string
  opponent: string
  name: string
  weapon: string | null
  opp_weapon: string | null
  headshot: boolean
  distance: number | null
  first: string | null
  place: string | null
  flags: string[]
  me: DuelSide
  them: DuelSide
}

export interface MatchBundle {
  demo_id: string
  player: string
  roster: RosterPlayer[]
  faceit?: {
    match_id: string
    configured: boolean
    unlinked?: boolean
    levels: Record<string, number>
    elo: Record<string, number>
    team_rating?: Record<string, { rating: number | null; win_probability: number | null }>
    team_names?: Record<string, string>
    rank_icons: Record<number, string>
  } | null
  match: { map: string | null; tickrate: number; players: number; rounds: number }
  filter_options: { weapons: string[]; classes: string[]; weapon_classes: Record<string, string> }
  tabs: {
    overview: {
      scores: Record<string, { score: number; parts: Array<[string, number]> }>
      table: PartsTable | null
      hero: Hero | null
    }
    shooting: {
      shots: number
      hits: number
      accuracy_pct: number | null
      headshot_hit_pct: number | null
      moving_shot_pct: number | null
      risky_shot_pct: number | null
      counter_strafe_pct: number | null
      first_shot_accuracy_pct: number | null
      median_aim_error: number | null
      median_duel_duration: number | null
      hitgroups: Record<string, number>
      damage_by_hitgroup: Record<string, number>
      table: TablePayload | null
    }
    duels: { table: TablePayload | null; replay: Record<string, { round: number; tick: number; victim: string }>; details: Duel[] }
    utility: { known: boolean; table: PartsTable | null }
    map: {
      map: string | null
      player_name?: string
      points: Row[]
      has_positions: boolean
      radar_uri: string | null
      radar_size: number
      has_lower: boolean
      weapon_icons: Record<string, [string, number, number]>
    }
    replay: { rounds: Row[]; has_data: boolean }
  }
}

interface HeroPlayer {
  sid: string
  name: string
  team: string
  team_name: string
  me: boolean
  rating: number | null
  kills: number | null
  deaths: number | null
  adr: number | null
}

interface Hero {
  team: string | null
  team_name: string | null
  score: number | null
  opp: number | null
  opp_name: string | null
  result: 'win' | 'loss' | 'tie' | null
  top: HeroPlayer[]
}

export const tabs = ['overview', 'shooting', 'duels', 'utility', 'map', 'replay'] as const

export type MatchTab = (typeof tabs)[number]

export function prettyMap(map: string | null): string {
  if (!map) return 'Match'
  const name = map.replace(/^(de|cs|ar)_/, '').replace(/_/g, ' ')
  return name.charAt(0).toUpperCase() + name.slice(1)
}
