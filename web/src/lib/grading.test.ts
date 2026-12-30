import { describe, expect, it } from 'vitest'
import { gradeColor, gradeMetric } from './grading'

describe('gradeMetric', () => {
  const rating = { bad: 0.9, good: 1.1, excellent: 1.4 }

  it('uses the four rating levels and keeps normal values neutral', () => {
    expect(gradeMetric(1.4, rating)).toBe('excellent')
    expect(gradeMetric(1.1, rating)).toBe('good')
    expect(gradeMetric(1.0, rating)).toBe('normal')
    expect(gradeMetric(0.9, rating)).toBe('normal')
    expect(gradeMetric(0.89, rating)).toBe('poor')
  })

  it('supports lower-is-better metrics', () => {
    expect(gradeMetric(1.5, { bad: 3, good: 1.5, lowerIsBetter: true })).toBe('good')
    expect(gradeMetric(2, { bad: 3, good: 1.5, lowerIsBetter: true })).toBe('normal')
    expect(gradeMetric(3.1, { bad: 3, good: 1.5, lowerIsBetter: true })).toBe('poor')
  })

  it('does not grade missing or non-finite values', () => {
    expect(gradeMetric(null, rating)).toBeNull()
    expect(gradeMetric(Number.NaN, rating)).toBeNull()
  })

  it('only assigns emphasis colors to non-neutral grades', () => {
    expect(gradeColor('normal')).toBeUndefined()
    expect(gradeColor(null)).toBeUndefined()
    expect(gradeColor('excellent')).toBe('var(--tier-rating-excellent)')
    expect(gradeColor('good')).toBe('var(--tier-rating-good)')
    expect(gradeColor('poor')).toBe('var(--tier-rating-poor)')
  })
})
