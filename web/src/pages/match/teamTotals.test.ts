import { describe, expect, it } from 'vitest'
import { type PartsTable } from './model'
import { teamValue } from './teamTotals'

const table = {
  cols: [{ k: 'kills' }],
  rows: [{ c: [[3]] }, { c: [[5]] }, { c: [[null]] }],
} as unknown as PartsTable

describe('teamValue', () => {
  it('sums or averages the players that have a number', () => {
    expect(teamValue(table, [0, 1, 2], 'kills', true)).toBe(8)
    expect(teamValue(table, [0, 1, 2], 'kills', false)).toBe(4)
    expect(teamValue(table, [2], 'kills', true)).toBeNull()
  })
})
