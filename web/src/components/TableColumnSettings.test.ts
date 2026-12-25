import { describe, expect, it } from 'vitest'
import { moveColumnKey, withVisibility } from './TableColumnSettings'

const prefs = { visible: ['name', 'a', 'b'], order: ['name', 'a', 'b', 'c'] }
const pinned = new Set(['name'])

describe('withVisibility', () => {
  it('adds and removes a column without touching the order', () => {
    expect(withVisibility(prefs, 'c', true)).toEqual({ visible: ['name', 'a', 'b', 'c'], order: prefs.order })
    expect(withVisibility(prefs, 'a', false)).toEqual({ visible: ['name', 'b'], order: prefs.order })
  })
})

describe('moveColumnKey', () => {
  it('moves a column before or after the target and keeps pinned ones first', () => {
    expect(moveColumnKey(prefs.order, 'c', 'a', 'before', pinned)).toEqual(['name', 'c', 'a', 'b'])
    expect(moveColumnKey(prefs.order, 'a', 'c', 'after', pinned)).toEqual(['name', 'b', 'c', 'a'])
    expect(moveColumnKey(prefs.order, 'b', 'a', 'before', pinned)).toEqual(['name', 'b', 'a', 'c'])
  })
  it('returns null for the same column, a pinned or an unknown one, and for a no-op move', () => {
    expect(moveColumnKey(prefs.order, 'a', 'a', 'before', pinned)).toBeNull()
    expect(moveColumnKey(prefs.order, 'name', 'a', 'before', pinned)).toBeNull()
    expect(moveColumnKey(prefs.order, 'a', 'name', 'before', pinned)).toBeNull()
    expect(moveColumnKey(prefs.order, 'a', 'zzz', 'before', pinned)).toBeNull()
    expect(moveColumnKey(prefs.order, 'zzz', 'a', 'before', pinned)).toBeNull()
    expect(moveColumnKey(prefs.order, 'a', 'b', 'before', pinned)).toBeNull()
  })
})
