import { Panel } from '../../components/viz'
import { type Translate } from '../../lib/i18n'
import { CompareRows } from './CompareRows'
import { type PartsTable } from './model'
import { COMPARED, teamValue, type Compared } from './teamTotals'

/** The two teams side by side: one split bar per number. */
export function TeamCompare({ table, columns = COMPARED, t }: { table: PartsTable; columns?: ReadonlyArray<Compared>; t: Translate }) {
  const [left, right] = table.parts
  if (!left || !right) return null
  const rows = columns.flatMap(([column, sum, digits, unit]) => {
    const a = teamValue(table, left.rows, column, sum)
    const b = teamValue(table, right.rows, column, sum)
    if (a == null || b == null) return []
    const label = table.cols.find((c) => c.k === column)?.l ?? column
    return [{ key: column, label, a, b, textA: `${a.toFixed(digits)}${unit}`, textB: `${b.toFixed(digits)}${unit}` }]
  })
  if (!rows.length) return null
  return (
    <Panel
      className="team-compare"
      title={t('ov_team_compare', 'Team comparison')}
      aside={
        <>
          <span className="team-key">{left.name}</span>
          <span className="team-key">{right.name}</span>
        </>
      }
    >
      <CompareRows rows={rows} />
    </Panel>
  )
}
