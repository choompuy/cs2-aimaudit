import { useMemo } from 'react'
import { DataTable, simplePayload, type SimpleColumn } from './DataTable'
import { formatCell, metricLabel } from '../lib/cells'
import { useTranslations } from '../lib/i18n'
import type { GradeThresholds } from '../lib/grading'
import { useMapArtwork } from '../lib/mapArtwork'
import { MapIcon } from './MapIcon'

type Row = Record<string, unknown>

const BAR_KEYS = new Set(['n', 'duels', 'shots', 'hits', 'count', 'thrown'])
const LOW_FIRST = new Set(['deaths', 'err_med', 'aim_err', 'dur_med'])
/** Good / bad thresholds: a value at or above the first is green, under the second red. */
const TIERS: Record<string, [number, number]> = {
  kd: [1.1, 0.9],
  rating: [1.1, 0.9],
  adr: [85, 65],
  kast: [75, 65],
  win_rate: [55, 45],
  wr: [55, 45],
  open_win_pct: [55, 45],
}
const RESULT_TONE: Record<string, string> = { win: 'positive', loss: 'negative', tie: 'normal', kill: 'positive', death: 'negative' }

/** Plain API rows through the one DataTable: [key, label] columns, generic formatting. */
export function RowsTable({
  rows = [],
  columns,
  ratingBands,
  settingsKey,
}: {
  rows?: Row[]
  columns?: Array<[string, string]>
  ratingBands?: [number, number, number]
  settingsKey?: string
}) {
  const { t } = useTranslations()
  const artwork = useMapArtwork(
    rows.flatMap((row) => (typeof row.map === 'string' ? [row.map] : [])),
    false,
    true,
  )
  const payload = useMemo(() => {
    const fields =
      columns ??
      (rows[0]
        ? Object.keys(rows[0])
            .slice(0, 8)
            .map((key) => [key, metricLabel(key, t)] as [string, string])
        : [])
    const cols: SimpleColumn<Row>[] = fields.map(([key, label], index) => ({
      key,
      label,
      format: (value) => formatCell(key, value, t),
      bar: BAR_KEYS.has(key),
      kind: key === 'result' ? 'badge' : key === 'rating' ? 'rating' : rows.some((r) => typeof r[key] === 'number') ? 'num' : 'text',
      grade:
        key === 'rating'
          ? ({ excellent: ratingBands?.[0] ?? 1.4, good: ratingBands?.[1] ?? 1.1, bad: ratingBands?.[2] ?? 0.9 } satisfies GradeThresholds)
          : undefined,
      tone: (value: unknown, row: Row) =>
        key === 'result' || key === 'score'
          ? (RESULT_TONE[String(row.result)] ?? null)
          : TIERS[key] && typeof value === 'number'
            ? value >= TIERS[key][0]
              ? 'positive'
              : value < TIERS[key][1]
                ? 'negative'
                : null
            : null,
      best: LOW_FIRST.has(key) ? 'low' : 'high',
      sticky: index === 0,
    }))
    return simplePayload(rows, cols, {
      empty: t('no_data', 'No data for the selected filters.'),
      stripe: (row) => RESULT_TONE[String(row.result)] ?? null,
      rowKey: (row, i) => String(row.demo_id ?? row.map ?? row.weapon ?? row.band ?? row.type ?? row.cause ?? row.tick ?? i),
    })
  }, [rows, columns, ratingBands, t])
  return (
    <DataTable
      payload={payload}
      settingsKey={settingsKey}
      renderCell={(column, row) => {
        if (column.k !== 'map' || typeof rows[row.i]?.map !== 'string') return undefined
        const name = String(rows[row.i].map).toLowerCase()
        const index = payload.cols.findIndex((item) => item.k === 'map')
        return (
          <span className="map-identity">
            <MapIcon src={artwork.data?.images[name]?.icon} />
            {row.c[index][1]}
          </span>
        )
      }}
    />
  )
}
