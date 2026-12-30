import { describe, expect, it } from 'vitest'
import { sameSlice } from './dashboard'

describe('sameSlice', () => {
  const key = ['dashboard', 'bundle', 'period=all', 'en', 'rating,kd', true]
  it('accepts a bundle asked for with the same parts', () => {
    expect(sameSlice(key, 'rating,kd', true)).toBe(true)
  })
  it("rejects another page's bundle (no matches, other series)", () => {
    expect(sameSlice(key, 'rating,kd', false)).toBe(false)
    expect(sameSlice(key, '', false)).toBe(false)
    expect(sameSlice(undefined, '', false)).toBe(false)
  })
})
