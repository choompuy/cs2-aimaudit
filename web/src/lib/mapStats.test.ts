import { describe, expect, it } from 'vitest'
import {
  deathReasons,
  hitGroups,
  olderHalf,
  placeStats,
  placeTrend,
  problemPlaces,
  strongPlaces,
  wilson,
  winShare,
  type MapPointRow,
  type PlaceThresholds,
} from './mapStats'

const TH: PlaceThresholds = { cs_speed: 80, iso_zone: 600, err_bad_deg: 0, place_min_n: 5 }

const duel = (over: MapPointRow = {}): MapPointRow => ({ result: 'kill', zone: 'Banana', demo_id: 'm1', ...over })

const many = (n: number, killShare: number, zone = 'Banana', over: MapPointRow = {}): MapPointRow[] =>
  Array.from({ length: n }, (_, i) => duel({ ...over, result: i < Math.round(n * killShare) ? 'kill' : 'death', zone }))

describe('wilson', () => {
  it('brackets a share and shrinks toward one half on thin samples', () => {
    const [lo, hi] = wilson(5, 10)!
    expect(lo).toBeLessThan(0.5)
    expect(hi).toBeGreaterThan(0.5)
    const thin = wilson(1, 2)!
    const thick = wilson(50, 100)!
    expect(thin[1] - thin[0]).toBeGreaterThan(thick[1] - thick[0])
  })
  it('is null without duels', () => {
    expect(wilson(0, 0)).toBeNull()
  })
})

describe('placeStats', () => {
  it('judges a place against the map share and flags thin samples', () => {
    // map: 60% wins overall; Banana wins 1 of 8 -> clearly below
    const points = [...many(20, 0.6, 'Mid'), ...many(8, 0.125, 'Banana')]
    const stats = placeStats(points, TH)
    const banana = stats.find((s) => s.name === 'Banana')!
    expect(banana.verdict).toBe('problem')
    expect(banana.excessDeaths).toBeGreaterThan(0)
    const mid = stats.find((s) => s.name === 'Mid')!
    expect(['good', 'even']).toContain(mid.verdict)
    const thin = placeStats([...points, duel({ zone: 'Alley', result: 'death' })], TH)
    expect(thin.find((s) => s.name === 'Alley')!.verdict).toBe('low')
  })

  it('ranks problems by deaths above the map expectation', () => {
    const points = [...many(20, 0.7, 'Good'), ...many(10, 0.1, 'BadA'), ...many(6, 0.0, 'BadB')]
    const problems = problemPlaces(placeStats(points, TH))
    expect(problems[0].name).toBe('BadA') // more duels -> more excess deaths than BadB
    expect(problems.map((p) => p.name)).toContain('BadB')
  })

  it('strongPlaces lists only clearly-above-average places', () => {
    const points = [...many(20, 0.9, 'Strong'), ...many(20, 0.4, 'Weak'), ...many(3, 1, 'Tiny')]
    const strong = strongPlaces(placeStats(points, TH))
    expect(strong.map((s) => s.name)).toEqual(['Strong'])
  })
})

describe('deathReasons', () => {
  const place = many(3, 0, 'Banana', { first: 'opp' }) // 3 deaths, all first-shot against
  const rest = many(10, 0.5, 'Mid')
  it('names a reason that dominates the place deaths', () => {
    expect(deathReasons(place, [...place, ...rest], TH)).toContain('first')
  })
  it('stays quiet under three deaths or without a lift', () => {
    expect(deathReasons(place.slice(0, 2), [...place, ...rest], TH)).toEqual([])
    const plain = many(6, 0.5, 'Banana')
    expect(deathReasons(plain, [...plain, ...rest], TH)).toEqual([])
  })
  it('caps at two reasons', () => {
    const hot = many(6, 0, 'Banana', { first: 'opp', flashed: true, speed: 200, nearest_mate: 2000, traded: false, aim_err: 5 })
    expect(deathReasons(hot, [...hot, ...rest], TH).length).toBeLessThanOrEqual(2)
  })
})

describe('placeTrend', () => {
  const matches = [
    { demo_id: 'm1', date: '2026-01-01' },
    { demo_id: 'm2', date: '2026-01-02' },
    { demo_id: 'm3', date: '2026-01-03' },
    { demo_id: 'm4', date: '2026-01-04' },
  ]
  it('compares halves of the sample by demo', () => {
    const oldIds = olderHalf(matches)
    expect(oldIds.has('m1')).toBe(true)
    expect(oldIds.has('m4')).toBe(false)
    const points = [
      ...many(6, 0.1, 'Banana', { demo_id: 'm1' }),
      ...many(6, 0.1, 'Banana', { demo_id: 'm2' }),
      ...many(6, 0.9, 'Banana', { demo_id: 'm3' }),
      ...many(6, 0.9, 'Banana', { demo_id: 'm4' }),
    ]
    const delta = placeTrend(points, oldIds)
    expect(delta).not.toBeNull()
    expect(delta!).toBeGreaterThan(50)
  })
  it('is null when a half is too thin', () => {
    const oldIds = olderHalf(matches)
    expect(placeTrend(many(3, 0.5, 'Banana', { demo_id: 'm1' }), oldIds)).toBeNull()
  })
})

describe('hitGroups', () => {
  it('sums hits and damage per body zone with shares', () => {
    const points = [duel({ hits: { head: [2, 200], chest: [1, 30] }, taken: { head: [1, 100] } }), duel({ hits: { head: [1, 100] } })]
    const hits = hitGroups(points, 'hits')
    expect(hits.find((h) => h.zone === 'head')).toMatchObject({ hits: 3, damage: 300 })
    expect(hits.find((h) => h.zone === 'head')!.share).toBeCloseTo(75)
    expect(hitGroups(points, 'taken')).toHaveLength(1)
  })
})

describe('winShare', () => {
  it('counts only decided duels', () => {
    expect(winShare([duel(), duel({ result: 'death' }), duel({ result: 'trade' })])).toBe(0.5)
    expect(winShare([duel({ result: 'trade' })])).toBeNull()
  })
})
