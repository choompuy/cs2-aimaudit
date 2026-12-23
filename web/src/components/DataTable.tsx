import { useMemo, useState, type CSSProperties, type MouseEvent, type ReactNode } from 'react'
import '../styles/table.css'
import { gradeColor, gradeMetric, type GradeThresholds } from '../lib/grading'
import { TableColumnSettings } from './TableColumnSettings'
import { useTablePreferences } from '../hooks/useTablePreferences'
import type { TableColumn } from '../lib/tableTypes'
import { PlayerIdentity, RankDisplay, type MatchRank } from './PlayerIdentity'
export type { TableColumn } from '../lib/tableTypes'

/** One cell: [sort value, display text, bar fraction, badge tone, grade 0..1]. */
type Cell = [string | number | null, string, number | null, string | null, number | null]

export interface TableRow {
  i: number
  k: string
  s: string | null
  c: Cell[]
}

export interface TablePayload {
  cols: TableColumn[]
  rows: TableRow[]
  sel: number | number[] | null
  empty: string
  icons: Record<string, [string, number, number]>
  tint: boolean
  players?: Record<string, MatchRank | null>
  rank_images?: Record<number, string>
}

export interface SortState {
  key: string | null
  dir: 1 | -1
}

interface DataTableProps {
  payload: TablePayload
  /** show every column, not only the Basic subset */
  full?: boolean
  /** row indices of this part of the table (a team); default: every row */
  only?: number[]
  /** controlled sort: tables of one page share it */
  sort?: SortState
  onSort?: (sort: SortState) => void
  onRowClick?: (row: TableRow) => void
  /** replaces the content of a cell; `text` is what the table would have shown */
  renderCell?: (column: TableColumn, row: TableRow, text: TableRow['c'][number][1]) => ReactNode
  /** extra trailing cell per row (row actions) */
  trailing?: { label: string; render: (row: TableRow) => ReactNode }
  /** fixed widths: stacked tables of one page line up */
  fixed?: boolean
  maxHeight?: number
  /** stable key for browser-persisted column preferences */
  settingsKey?: string
}

const NO_SORT: SortState = { key: null, dir: 1 }

// the 2D replay's kill / death marks (Lucide, ISC): a crosshair, a skull
const MARKS: Record<string, ReactNode> = {
  kill: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M22 12h-4M6 12H2M12 6V2M12 22v-4" />
    </>
  ),
  death: (
    <>
      <path d="m12.5 17-.5-1-.5 1h1z" />
      <path d="M15 22a1 1 0 0 0 1-1v-1a2 2 0 0 0 1.56-3.25 8 8 0 1 0-11.12 0A2 2 0 0 0 8 20v1a1 1 0 0 0 1 1z" />
      <circle cx="15" cy="12" r="1" />
      <circle cx="9" cy="12" r="1" />
    </>
  ),
}

/** a text cut by the CSS max-width gets its whole text as the tooltip */
const revealCut = (text: string) => (event: MouseEvent<HTMLElement>) => {
  const node = event.currentTarget
  if (node.scrollWidth > node.clientWidth) node.title = text
}

function compare(a: TableRow, b: TableRow, ci: number, dir: number): number {
  const x = a.c[ci][0],
    y = b.c[ci][0]
  if (x == null && y == null) return a.i - b.i
  if (x == null) return 1
  if (y == null) return -1
  const r =
    typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true, sensitivity: 'base' })
  return r === 0 ? a.i - b.i : r * dir
}

/** Header click cycle: best first, reversed, back to the server order. */
function nextSort(current: SortState, col: TableColumn): SortState {
  const first = col.f === 'asc' ? 1 : -1
  if (current.key !== col.k) return { key: col.k, dir: first }
  if (current.dir === first) return { key: col.k, dir: -first as 1 | -1 }
  return NO_SORT
}

const iconStyle = (ico: [string, number, number], ratio?: number) =>
  ({
    '--ico': `url("${ico[0]}")`,
    '--ar': String(ratio ?? (ico[1] && ico[2] ? ico[1] / ico[2] : 3)),
  }) as CSSProperties

const columnClass = (c: TableColumn) =>
  [c.b ? 'bar' : '', c.s ? 'stick' : '', c.k === 'match_rank' ? 'rank-column' : ''].filter(Boolean).join(' ') || undefined

/** What one cell shows, by the column's kind: icon, rating, badge or a plain graded value. */
function CellContent({ c, cell, icons }: { c: TableColumn; cell: Cell; icons: DataTableProps['payload']['icons'] }) {
  const icon = (key: string | number | null) => (key == null ? undefined : icons[String(key)])
  const ico = c.t === 'icon' ? icon(cell[0]) : undefined
  if (ico) {
    return (
      <>
        <span className="ic" role="img" aria-label={cell[1]} title={cell[1]} style={iconStyle(ico)} />
        {c.n && <span className="val nm">{cell[1]}</span>}
      </>
    )
  }
  if (c.t === 'rating') {
    const level = c.g ? gradeMetric(typeof cell[0] === 'number' ? cell[0] : null, c.g) : null
    const color = gradeColor(level)
    return (
      <span className={`rating-cell${level ? ` rating-${level}` : ''}`} style={color ? { color } : undefined}>
        {cell[1]}
      </span>
    )
  }
  if (c.t === 'badge' && cell[1] !== '') {
    const raw = String(cell[0])
    const skull = raw === 'death' ? icon('skull') : undefined
    const mark = !c.mk ? null : skull ? (
      <span className="mk ic" style={iconStyle(skull, 1)} />
    ) : (
      MARKS[raw] && (
        <span className="mk">
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            {MARKS[raw]}
          </svg>
        </span>
      )
    )
    return (
      <span className={`badge${cell[3] ? ` tone-${cell[3]}` : ''}`}>
        {mark}
        {cell[1]}
      </span>
    )
  }
  const grade = c.g ? gradeMetric(typeof cell[0] === 'number' ? cell[0] : null, c.g) : gradeMetric(cell[4], { quality: true })
  const color = gradeColor(grade)
  return (
    <span
      className={`val${cell[3] && c.t !== 'text' ? ` tc tone-${cell[3]}` : ''}`}
      onMouseEnter={revealCut(cell[1])}
      style={color ? { color } : undefined}
    >
      {cell[1]}
    </span>
  )
}

export function DataTable({
  payload,
  full = false,
  only,
  sort,
  onSort,
  onRowClick,
  renderCell,
  trailing,
  fixed = false,
  maxHeight,
  settingsKey,
}: DataTableProps) {
  const [ownSort, setOwnSort] = useState<SortState>(NO_SORT)
  const current = sort ?? ownSort
  const setSort = onSort ?? setOwnSort
  const defaultKeys = useMemo(() => payload.cols.filter((column) => full || column.bs).map((column) => column.k), [payload.cols, full])
  const { preferences, updatePreferences } = useTablePreferences(settingsKey, payload.cols, defaultKeys)
  const visibleSet = useMemo(() => new Set(preferences.visible), [preferences.visible])
  const columnByKey = useMemo(() => new Map<string, TableColumn>(payload.cols.map((column) => [column.k, column] as const)), [payload.cols])
  const shown = useMemo(
    () =>
      preferences.order
        .map((key) => columnByKey.get(key))
        .filter((column): column is TableColumn => Boolean(column && visibleSet.has(column.k)))
        .map((column) => ({ c: column, ci: payload.cols.findIndex((item) => item.k === column.k) })),
    [preferences.order, columnByKey, visibleSet, payload.cols],
  )
  const settings = <TableColumnSettings columns={payload.cols} defaults={defaultKeys} preferences={preferences} onChange={updatePreferences} />

  const rows = useMemo(() => {
    const keep = only ? new Set(only) : null
    const list = keep ? payload.rows.filter((r) => keep.has(r.i)) : payload.rows.slice()
    const ci = current.key == null ? -1 : payload.cols.findIndex((c) => c.k === current.key)
    return ci < 0 ? list : list.sort((a, b) => compare(a, b, ci, current.dir))
  }, [payload, only, current])

  if (!rows.length)
    return (
      <div className="aa-table">
        {settings}
        <div className="aa-wrap">
          <div className="aa-empty">{payload.empty}</div>
        </div>
      </div>
    )

  const tableClass = ['aa-t', payload.tint ? 'tint' : '', fixed ? 'fixed' : ''].filter(Boolean).join(' ')
  return (
    <div className="aa-table">
      {settings}
      <div className="aa-wrap" style={maxHeight ? { maxHeight } : undefined}>
        <table
          className={tableClass}
          style={
            fixed ? { minWidth: `calc(12rem + ${shown.length - 1} * 5rem + ${shown.some(({ c }) => c.k === 'match_rank') ? 8 : 0}rem)` } : undefined
          }
        >
          <TableHead shown={shown} current={current} setSort={setSort} trailing={trailing} />
          <TableBody
            rows={rows}
            shown={shown}
            onRowClick={onRowClick}
            icons={payload.icons}
            players={payload.players}
            rankImages={payload.rank_images}
            trailing={trailing}
            renderCell={renderCell}
          />
        </table>
      </div>
    </div>
  )
}

type ShownColumn = { c: TableColumn; ci: number }

function TableHead({
  shown,
  current,
  setSort,
  trailing,
}: {
  shown: ShownColumn[]
  current: SortState
  setSort: (sort: SortState) => void
  trailing?: DataTableProps['trailing']
}) {
  return (
    <thead>
      <tr>
        {shown.map(({ c }) => {
          const active = current.key === c.k
          return (
            <th
              key={c.k}
              className={columnClass(c)}
              title={c.h || undefined}
              tabIndex={0}
              aria-sort={active ? (current.dir === 1 ? 'ascending' : 'descending') : undefined}
              style={c.mw ? { minWidth: `${c.mw}rem`, width: `${c.mw}rem` } : undefined}
              onClick={() => setSort(nextSort(current, c))}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  setSort(nextSort(current, c))
                }
              }}
            >
              <span className="lbl">{c.l}</span>
              <span className="arrow">{active && current.dir === 1 ? '▲' : '▼'}</span>
            </th>
          )
        })}
        {trailing && <th className="act">{trailing.label}</th>}
      </tr>
    </thead>
  )
}

function TableBody({
  rows,
  shown,
  onRowClick,
  icons,
  players,
  rankImages,
  trailing,
  renderCell,
}: {
  rows: TableRow[]
  shown: ShownColumn[]
  onRowClick?: DataTableProps['onRowClick']
  icons: TablePayload['icons']
  players?: TablePayload['players']
  rankImages?: TablePayload['rank_images']
  trailing?: DataTableProps['trailing']
  renderCell?: DataTableProps['renderCell']
}) {
  return (
    <tbody>
      {rows.map((r) => {
        const cls = [r.s ? `stripe stripe-${r.s}` : '', onRowClick ? 'clk' : ''].filter(Boolean).join(' ')
        return (
          <tr
            key={r.k}
            className={cls || undefined}
            tabIndex={onRowClick ? 0 : undefined}
            onClick={onRowClick ? () => onRowClick(r) : undefined}
            onKeyDown={
              onRowClick
                ? (e) => {
                    if (e.key === 'Enter') onRowClick(r)
                  }
                : undefined
            }
          >
            {shown.map(({ c, ci }) => {
              const cell = r.c[ci]
              return (
                <td key={c.k} className={columnClass(c)}>
                  <div className={`cell tone-${c.tn}`}>
                    {cell[2] != null && cell[2] > 0.004 && <div className="bar-fill" style={{ width: `${(cell[2] * 100).toFixed(1)}%` }} />}
                    {renderCell?.(c, r, cell[1]) ??
                      (c.k === 'player' && players ? (
                        <PlayerIdentity steamId={r.k} name={cell[1]} />
                      ) : c.k === 'match_rank' && players ? (
                        <RankDisplay rank={players[r.k]} rankImages={rankImages} />
                      ) : (
                        <CellContent c={c} cell={cell} icons={icons} />
                      ))}
                  </div>
                </td>
              )
            })}
            {trailing && (
              <td className="act" onClick={(e) => e.stopPropagation()}>
                <div className="cell">{trailing.render(r)}</div>
              </td>
            )}
          </tr>
        )
      })}
    </tbody>
  )
}

/** A client-side column for plain row objects (tables that are not in tables.toml). */
export interface SimpleColumn<R> {
  key: string
  label: string
  kind?: 'num' | 'text' | 'badge' | 'rating'
  /** the display text; default String(value) */
  format?: (value: unknown, row: R) => string
  /** badge tone of a value */
  tone?: (value: unknown, row: R) => string | null
  /** background bar: share of the column maximum */
  bar?: boolean
  /** what sorts first */
  best?: 'high' | 'low'
  sticky?: boolean
  /** part of the default visible set; false keeps the column opt-in via settings */
  basic?: boolean
  /** Rating / metric grade from the editable benchmark bands. */
  grade?: GradeThresholds
}

/** Build a TablePayload from plain rows, so every grid draws through one component. */
export function simplePayload<R extends Record<string, unknown>>(
  rows: R[],
  columns: SimpleColumn<R>[],
  options: { empty: string; rowKey?: (row: R, index: number) => string; stripe?: (row: R) => string | null },
): TablePayload {
  const maxima = columns.map((c) =>
    c.bar ? Math.max(0, ...rows.map((r) => (typeof r[c.key] === 'number' && Number.isFinite(r[c.key]) ? (r[c.key] as number) : 0))) : 0,
  )
  return {
    cols: columns.map((c) => {
      const kind = c.kind ?? 'num'
      return {
        k: c.key,
        l: c.label,
        t: kind,
        b: Boolean(c.bar),
        tn: 'normal',
        h: '',
        f: kind === 'text' || kind === 'badge' || c.best === 'low' ? 'asc' : 'desc',
        s: Boolean(c.sticky),
        n: false,
        mk: false,
        mw: 0,
        bs: c.basic ?? true,
        g: c.grade ?? null,
      }
    }),
    rows: rows.map((row, i) => ({
      i,
      k: options.rowKey?.(row, i) ?? String(i),
      s: options.stripe?.(row) ?? null,
      c: columns.map((c, ci): Cell => {
        const value = row[c.key]
        const raw = typeof value === 'number' ? (Number.isFinite(value) ? value : null) : value == null ? null : String(value)
        const text = c.format ? c.format(value, row) : value == null ? '—' : String(value)
        const frac = c.bar && typeof raw === 'number' && maxima[ci] > 0 ? raw / maxima[ci] : null
        return [raw, text, frac, c.tone?.(value, row) ?? null, null]
      }),
    })),
    sel: null,
    empty: options.empty,
    icons: {},
    tint: false,
  }
}
