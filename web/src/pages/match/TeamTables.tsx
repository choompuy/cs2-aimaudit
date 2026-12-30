import { Button } from '../../components/Controls'
import { FaceitBadge } from '../../components/FaceitBadge'
import { useState, type ReactNode } from 'react'
import { type Translate } from '../../lib/i18n'
import { DataTable, type SortState } from '../../components/DataTable'
import { type MatchBundle, type TeamPart, type PartsTable } from './model'

export function Segmented<V extends string>({ value, options, onChange }: { value: V; options: Array<[V, string]>; onChange: (value: V) => void }) {
  return (
    <div className="period-switch">
      {options.map(([id, label]) => (
        <Button variant="unstyled" key={id} className={value === id ? 'selected' : ''} onClick={() => onChange(id)}>
          {label}
        </Button>
      ))}
    </div>
  )
}

/** One table per team (shared sort and column widths) or one table of everybody. */
export function TeamTables({
  table,
  t,
  head,
  settingsKey,
  onRowClick,
  faceit,
}: {
  table: PartsTable
  t: Translate
  head?: (part: TeamPart | null) => ReactNode
  settingsKey: string
  onRowClick?: (row: PartsTable['rows'][number]) => void
  faceit?: MatchBundle['faceit']
}) {
  const [mode, setMode] = useState<'team' | 'players'>('team')
  const [sort, setSort] = useState<SortState>({ key: null, dir: 1 })
  const renderCell = (column: { k: string }, row: PartsTable['rows'][number]) => {
    if (column.k !== 'match_rank' || !faceit) return undefined
    const level = faceit.levels[row.k]
    if (level == null) return undefined
    return <FaceitBadge level={level} icons={faceit.rank_icons} />
  }
  return (
    <>
      <div className="table-controls">
        <Segmented
          value={mode}
          onChange={setMode}
          options={[
            ['team', t('ov_mode_team', 'By team')],
            ['players', t('ov_mode_players', 'All players')],
          ]}
        />
      </div>
      <div className="teams-scroll-wrap">
        {mode === 'players' ? (
          <section className="team-block">
            <DataTable payload={table} settingsKey={settingsKey} onRowClick={onRowClick} sort={sort} onSort={setSort} fixed renderCell={renderCell} />
          </section>
        ) : (
          table.parts.map((part) => (
            <>
              {head?.(part)}
              <section className="team-block" key={part.team}>
                <DataTable
                  payload={table}
                  only={part.rows}
                  settingsKey={settingsKey}
                  onRowClick={onRowClick}
                  sort={sort}
                  onSort={setSort}
                  fixed
                  renderCell={renderCell}
                />
              </section>
            </>
          ))
        )}
      </div>
    </>
  )
}
