import { describe, expect, it } from 'vitest'
import { groupSideWins } from './sideScores'

describe('groupSideWins', () => {
  it('combines repeated sides in an interrupted match', () => {
    expect(
      groupSideWins([
        ['T', 1],
        ['T', 0],
      ]),
    ).toEqual([['T', 1]])
  })

  it('combines overtime wins while preserving side order', () => {
    expect(
      groupSideWins([
        ['CT', 4],
        ['T', 3],
        ['CT', 2],
      ]),
    ).toEqual([
      ['CT', 6],
      ['T', 3],
    ])
    expect(groupSideWins([])).toEqual([])
  })
})
