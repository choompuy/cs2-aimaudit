import { describe, expect, it } from 'vitest'
import { duelSummary } from './duelStats'
import { type Duel, type DuelSide } from './model'

const side = (over: Partial<DuelSide>): DuelSide => ({
  reaction_ms: null,
  damage_ms: null,
  aim_err: null,
  speed: null,
  stop: null,
  counter_strafe: null,
  shots: 0,
  hits: 0,
  damage: 0,
  ...over,
})
const duel = (result: string, first: string, me: Partial<DuelSide>, them: Partial<DuelSide>) =>
  ({ result, first, me: side(me), them: side(them) }) as Duel

describe('duelSummary', () => {
  it('sums both sides up over the same duels, skipping what is unknown', () => {
    const { me, them } = duelSummary([
      duel('kill', 'me', { reaction_ms: 200, stop: 'stopped', counter_strafe: true, shots: 4, hits: 2, damage: 100 }, { shots: 2 }),
      duel('death', 'opponent', { reaction_ms: 400, stop: 'moving', counter_strafe: false }, { reaction_ms: 150, shots: 2, hits: 1 }),
    ])
    expect([me.wins, me.reaction_ms, me.first, me.still, me.counter_strafe, me.accuracy, me.damage]).toEqual([1, 300, 50, 50, 50, 50, 100])
    expect([them.wins, them.reaction_ms, them.still, them.accuracy]).toEqual([1, 150, null, 25])
  })
})
