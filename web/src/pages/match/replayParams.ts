/** The match URL carries the filters plus what the 2D replay shows: `round`, and the duel
    opened from the duels table (`tick` + `victim`). */
export function withoutDuel(params: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams(params)
  next.delete('tick')
  next.delete('victim')
  return next
}

export function withRound(params: URLSearchParams, round: number): URLSearchParams {
  const next = withoutDuel(params)
  next.set('round', String(round))
  return next
}

export function withDuel(params: URLSearchParams, duel: { round: number; tick: number; victim: string }): URLSearchParams {
  const next = withRound(params, duel.round)
  next.set('tick', String(duel.tick))
  next.set('victim', duel.victim)
  return next
}
