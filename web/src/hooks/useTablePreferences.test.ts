import { describe, expect, it } from 'vitest'
import { normalizeColumnPreferences } from '../lib/tablePreferences'
import type { TableColumn } from '../lib/tableTypes'

const columns: TableColumn[] = [
  { k: 'name', l: 'Name', t: 'text', b: false, tn: '', h: '', f: 'asc', s: true, n: false, mk: false, mw: 0, bs: true },
  { k: 'kills', l: 'Kills', t: 'num', b: false, tn: '', h: '', f: 'desc', s: false, n: false, mk: false, mw: 0, bs: true },
  { k: 'deaths', l: 'Deaths', t: 'num', b: false, tn: '', h: '', f: 'desc', s: false, n: false, mk: false, mw: 0, bs: false },
]

describe('normalizeColumnPreferences', () => {
  it('keeps only known columns and removes duplicates', () => {
    expect(
      normalizeColumnPreferences({ visible: ['kills', 'kills', 'unknown'], order: ['deaths', 'kills', 'unknown'] }, columns, ['name', 'kills']),
    ).toEqual({ visible: ['kills'], order: ['name', 'deaths', 'kills'] })
  })

  it('keeps sticky columns at the beginning of the order', () => {
    expect(normalizeColumnPreferences({ visible: ['name', 'kills'], order: ['deaths', 'kills', 'name'] }, columns, ['name', 'kills']).order).toEqual([
      'name',
      'deaths',
      'kills',
    ])
  })

  it('falls back to the default visible columns when saved data is empty or invalid', () => {
    expect(normalizeColumnPreferences({ visible: [], order: [] }, columns, ['name', 'kills']).visible).toEqual(['name', 'kills'])
    expect(normalizeColumnPreferences(null, columns, ['name']).visible).toEqual(['name'])
  })

  it('retains new columns when an older preference record is loaded', () => {
    expect(normalizeColumnPreferences({ visible: ['kills'], order: ['kills'] }, columns, ['name', 'kills'])).toEqual({
      visible: ['kills'],
      order: ['name', 'kills', 'deaths'],
    })
  })
})
