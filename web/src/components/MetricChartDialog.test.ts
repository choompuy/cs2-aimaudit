import { describe, expect, it } from 'vitest'
import { matchAtX } from './MetricChartDialog'

// a 474px chart at x=100: 58px of axis and 16px of margin leave 400px, 100px per match
const chart = { querySelector: () => ({ getBoundingClientRect: () => ({ left: 100, width: 474 }) }) } as unknown as HTMLElement

describe('matchAtX', () => {
  it('picks the match whose slot is under the pointer', () => {
    expect(matchAtX(chart, 100 + 58 + 50, 4)).toBe(0)
    expect(matchAtX(chart, 100 + 58 + 250, 4)).toBe(2)
  })
  it('clamps to the ends and gives null without a chart or matches', () => {
    expect(matchAtX(chart, 0, 4)).toBe(0)
    expect(matchAtX(chart, 2000, 4)).toBe(3)
    expect(matchAtX(null, 200, 4)).toBeNull()
    expect(matchAtX(chart, 200, 0)).toBeNull()
  })
})
