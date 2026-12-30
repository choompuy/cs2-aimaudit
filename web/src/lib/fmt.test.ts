import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { fmtDeg, fmtMoney, fmtPct, fmtRatio, fmtSeconds } from './fmt'

const vectors = JSON.parse(readFileSync(fileURLToPath(new URL('../../../tests/vectors/fmt.json', import.meta.url)), 'utf8')) as Array<{
  fn: string
  value: number | null
  nd?: number
  expected: string
}>
const formatters = { fmt_ratio: fmtRatio, fmt_pct: fmtPct, fmt_deg: fmtDeg, fmt_s: fmtSeconds, fmt_money: fmtMoney }

describe('shared formatter vectors', () => {
  it.each(vectors)('$fn($value) -> $expected', ({ fn, value, nd, expected }) => {
    const formatter = formatters[fn as keyof typeof formatters] as (value: number | null, digits?: number) => string
    expect(formatter(value, nd)).toBe(expected)
  })
})
