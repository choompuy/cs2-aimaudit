import { describe, expect, it } from 'vitest'
import { competitiveRankName, competitiveRankTooltip } from './rankNames'

describe('competitive rank names', () => {
  it('names the first, second and highest ranks in both languages', () => {
    expect(competitiveRankName(1, 'en')).toBe('Silver I')
    expect(competitiveRankName(2, 'ru')).toBe('Серебро — II')
    expect(competitiveRankName(18, 'en')).toBe('The Global Elite')
    expect(competitiveRankName(18, 'ru')).toBe('Всемирная элита')
    expect(competitiveRankName(0, 'en')).toBeUndefined()
  })

  it('describes rank changes on the rank icon', () => {
    expect(competitiveRankTooltip(17, 18, 'ru')).toBe('Великий магистр высшего ранга → Всемирная элита')
    expect(competitiveRankTooltip(2, 1, 'en')).toBe('Silver II → Silver I')
    expect(competitiveRankTooltip(18, 18, 'en')).toBe('The Global Elite')
  })
})
