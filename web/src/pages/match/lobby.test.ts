import { describe, expect, it } from 'vitest'
import { type TablePayload } from '../../components/DataTable'
import { byPlace, matchups, standing } from './lobby'

const table = (cols: string[], rows: Array<[string, ...unknown[]]>) =>
  ({
    cols: cols.map((k) => ({ k, l: k })),
    rows: rows.map(([k, ...values]) => ({ k, c: values.map((v) => [v, String(v)]) })),
  }) as unknown as TablePayload

describe('standing', () => {
  const rating = table(
    ['rating'],
    [
      ['a', 1.2],
      ['b', 0.8],
      ['c', 1.6],
      ['d', null],
    ],
  )

  it('places a player among those with a number, in either direction', () => {
    expect([standing(rating, 'a', 'rating')?.place, standing(rating, 'a', 'rating')?.of]).toEqual([2, 3])
    expect(standing(rating, 'b', 'rating', true)?.place).toBe(1)
    expect(standing(rating, 'b', 'rating', true)?.marks.find((m) => m.sid === 'b')?.at).toBe(1)
    expect(standing(rating, 'd', 'rating')).toBeNull()
  })
})

describe('matchups', () => {
  it('counts kills and deaths per opponent, the busiest first', () => {
    const duels = table(
      ['result', 'opponent'],
      [
        ['1', 'kill', 'x'],
        ['2', 'death', 'y'],
        ['3', 'death', 'y'],
        ['4', 'kill', 'y'],
      ],
    )
    expect(matchups(duels, 'opponent')).toEqual([
      { name: 'y', kills: 1, deaths: 2 },
      { name: 'x', kills: 1, deaths: 0 },
    ])
  })
})

describe('byPlace', () => {
  it('groups by where the player stood and skips unnamed places', () => {
    const points = [
      { zone: 'Pit', result: 'death' },
      { zone: 'Pit', result: 'kill' },
      { zone: '', result: 'kill' },
    ]
    expect(byPlace(points)).toEqual([{ name: 'Pit', kills: 1, deaths: 1 }])
  })
})
