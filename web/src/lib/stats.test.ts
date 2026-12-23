import { describe, expect, it } from 'vitest'
import { gradeOf, histogram, isNotable, linearTrend, median, scalePosition, type Benchmark } from './stats'

const high: Benchmark = { best: 'high', bands: [1.4, 1.1, 0.9] }
const low: Benchmark = { best: 'low', bands: [2, 4, 6] }

describe('benchmarks', () => {
  it('grades both directions', () => {
    expect([1.5, 1.2, 1, 0.5].map((v) => gradeOf(v, high))).toEqual(['excellent', 'good', 'normal', 'poor'])
    expect([1, 3, 5, 9].map((v) => gradeOf(v, low))).toEqual(['excellent', 'good', 'normal', 'poor'])
  })

  it('places a value on four equal zones', () => {
    expect([0.9, 1.1, 1.4].map((v) => Math.round(scalePosition(v, high)))).toEqual([25, 50, 75])
    expect(scalePosition(4, low)).toBe(50)
    expect([scalePosition(-5, high), scalePosition(50, high)]).toEqual([0, 100])
  })

  it('ignores a change that is too small to matter', () => {
    expect(isNotable(0.02, high)).toBe(false)
    expect(isNotable(-0.1, high)).toBe(true)
  })
})

describe('series', () => {
  it('fits a line over the known values', () => {
    expect(linearTrend([1, null, 3])).toEqual([1, 2, 3])
    expect(linearTrend([1])).toEqual([null])
  })

  it('takes the median and bins values', () => {
    expect([median([3, 1, 2]), median([4, 2]), median([])]).toEqual([2, 3, null])
    expect(histogram([0, 0.9, 1.0, 9], 0.5, 2).map((b) => b.count)).toEqual([1, 1, 1, 1])
  })
})
