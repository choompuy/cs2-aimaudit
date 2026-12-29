import { create } from 'zustand'

export interface ReplayGo {
  round: number
  tick: number
  victim: string
}

interface ReplayTarget {
  round: number | null
  tick: string | null
  victim: string | null
  /** Open the replay on a duel picked in the duels table or on the map. */
  open: (go: ReplayGo) => void
  /** The round the replay canvas moved to; drops the duel highlight like the old `round` param did. */
  setRound: (round: number) => void
  /** Leaving a duel view: keeps the round, drops tick + victim. */
  clearDuel: () => void
}

/** What the 2D replay shows, kept outside the URL: the round and the duel opened from a table row. */
export const useReplayTarget = create<ReplayTarget>((set) => ({
  round: null,
  tick: null,
  victim: null,
  open: (go) => set({ round: go.round, tick: String(go.tick), victim: go.victim }),
  setRound: (round) => set({ round, tick: null, victim: null }),
  clearDuel: () => set({ tick: null, victim: null }),
}))
