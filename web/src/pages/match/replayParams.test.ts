import { describe, expect, it } from 'vitest'
import { withDuel, withoutDuel, withRound } from './replayParams'

const filtered = new URLSearchParams('side=T&weapons=ak47')

describe('replay URL params', () => {
  it('opens a duel and keeps the filters', () => {
    const next = withDuel(filtered, { round: 3, tick: 500, victim: '7' })
    expect(next.toString()).toBe('side=T&weapons=ak47&round=3&tick=500&victim=7')
  })

  it('drops the duel when the round changes or the tab is left', () => {
    const duel = withDuel(filtered, { round: 3, tick: 500, victim: '7' })
    expect(withRound(duel, 4).toString()).toBe('side=T&weapons=ak47&round=4')
    expect(withoutDuel(duel).toString()).toBe('side=T&weapons=ak47&round=3')
  })
})
