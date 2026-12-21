import { describe, expect, it } from 'vitest'
import { withMovedColumn, withVisibility } from './TableColumnSettings'

const prefs = { visible: ['name', 'a', 'b'], order: ['name', 'a', 'b', 'c'] }
const pinned = new Set(['name'])

describe('withVisibility', () => {
  it('adds and removes a column without touching the order', () => {
    expect(withVisibility(prefs, 'c', true)).toEqual({ visible: ['name', 'a', 'b', 'c'], order: prefs.order })
    expect(withVisibility(prefs, 'a', false)).toEqual({ visible: ['name', 'b'], order: prefs.order })
  })
})

describe('withMovedColumn', () => {
  it('swaps a column with its neighbour and keeps the pinned ones first', () => {
    expect(withMovedColumn(prefs, 'b', -1, pinned).order).toEqual(['name', 'b', 'a', 'c'])
    expect(withMovedColumn(prefs, 'a', 1, pinned).order).toEqual(['name', 'b', 'a', 'c'])
  })
  it('does nothing at the ends, for a pinned or an unknown column', () => {
    expect(withMovedColumn(prefs, 'a', -1, pinned)).toBe(prefs)
    expect(withMovedColumn(prefs, 'c', 1, pinned)).toBe(prefs)
    expect(withMovedColumn(prefs, 'name', 1, pinned)).toBe(prefs)
    expect(withMovedColumn(prefs, 'zzz', 1, pinned)).toBe(prefs)
  })
})
