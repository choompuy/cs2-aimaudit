import { median } from '../../lib/stats'
import { type Duel, type DuelSide } from './model'

export interface SideSummary {
  wins: number
  reaction_ms: number | null
  damage_ms: number | null
  aim_err: number | null
  /** percent of duels this side fired first */
  first: number | null
  /** percent of first shots fired standing still (stopped or not moving) */
  still: number | null
  counter_strafe: number | null
  accuracy: number | null
  damage: number
}

const share = (part: number, whole: number) => (whole ? (part / whole) * 100 : null)

function summarize(duels: Duel[], who: 'me' | 'them'): SideSummary {
  const sides = duels.map((d) => d[who])
  const known = (key: 'reaction_ms' | 'damage_ms' | 'aim_err') => median(sides.flatMap((s) => s[key] ?? []))
  const stops = sides.filter((s) => s.stop)
  const taps = sides.filter((s) => s.counter_strafe != null)
  const shots = sides.reduce((sum, s) => sum + s.shots, 0)
  return {
    wins: duels.filter((d) => d.result === (who === 'me' ? 'kill' : 'death')).length,
    reaction_ms: known('reaction_ms'),
    damage_ms: known('damage_ms'),
    aim_err: known('aim_err'),
    first: share(duels.filter((d) => d.first === (who === 'me' ? 'me' : 'opponent')).length, duels.length),
    still: share(stops.filter((s: DuelSide) => s.stop !== 'moving').length, stops.length),
    counter_strafe: share(taps.filter((s) => s.counter_strafe).length, taps.length),
    accuracy: share(
      sides.reduce((sum, s) => sum + s.hits, 0),
      shots,
    ),
    damage: sides.reduce((sum, s) => sum + s.damage, 0),
  }
}

/** Both sides of a set of duels, summed up the same way. */
export const duelSummary = (duels: Duel[]) => ({ me: summarize(duels, 'me'), them: summarize(duels, 'them') })
