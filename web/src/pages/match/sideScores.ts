/** Sum round wins on each side, including interrupted halves and overtime. */
export function groupSideWins(parts: Array<[string, number]>): Array<[string, number]> {
  const wins = new Map<string, number>()
  for (const [side, count] of parts) wins.set(side, (wins.get(side) ?? 0) + count)
  return [...wins]
}
