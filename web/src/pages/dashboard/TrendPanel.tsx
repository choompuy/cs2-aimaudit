import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Select } from '../../components/Controls'
import { MatchSummary } from '../../components/MatchSummary'
import { RankDisplay, type MatchRank } from '../../components/PlayerIdentity'
import { api } from '../../lib/api'
import { prettyMap } from '../../lib/cells'
import { Panel } from '../../components/viz'
import { type Translate } from '../../lib/i18n'
import { useAppStore } from '../../store/app'

type Mode = 'premier' | 'competitive' | 'faceit'
type RankRow = {
  demo_id: string | null
  map: string
  date: string
  kind: Mode
  type: number
  value: number
  level?: number | null
  elo?: number | null
  inferred: boolean
  result: string
  score: [number, number] | null
  page_url?: string | null
}
type RankResponse = {
  rows: RankRow[]
  pending: boolean
  rank_images: Record<number, string>
  faceit_icons?: Record<number, string>
}

const MODES: Array<[Mode, string, string]> = [
  ['premier', 'kind_premier', 'Matchmaking (Premier)'],
  ['competitive', 'kind_competitive', 'Matchmaking (Competitive)'],
  ['faceit', 'kind_faceit', 'FACEIT'],
]

function rankAt(type: number, value: number): MatchRank {
  return { type, old: value, new: value, change: 0, wins: 0 }
}

function axisTicks(values: number[], competitive: boolean, fine = false): number[] {
  if (!values.length) return []
  const min = Math.min(...values)
  const max = Math.max(...values)
  if (competitive) {
    const lo = Math.max(1, min - 1)
    const hi = Math.min(18, max + 1)
    return Array.from({ length: hi - lo + 1 }, (_, i) => lo + i)
  }
  // FACEIT ELO needs a finer grid than the Valve rating ladder (unit 100).
  const unit = fine ? 100 : 1000
  const lo = Math.max(0, Math.floor(min / unit) * unit)
  const hi = Math.max(lo + unit, Math.ceil(max / unit) * unit)
  const step = Math.max(unit, Math.ceil((hi - lo) / 6 / unit) * unit)
  return Array.from({ length: Math.floor((hi - lo) / step) + 1 }, (_, i) => lo + i * step)
}

/** Rank history uses separate scales for each mode and competitive map. */
export function TrendPanel({ filterKey, t }: { filterKey: string; t: Translate }) {
  const [selectedMode, setMode] = useState<Mode>()
  const [selectedMap, setMap] = useState('')
  const language = useAppStore((state) => state.language)
  const navigate = useNavigate()
  const query = useQuery({
    queryKey: ['dashboard', 'ranks', filterKey],
    queryFn: () => api<RankResponse>(`/api/dashboard/ranks?${filterKey}`),
    refetchInterval: (q) => (q.state.data?.pending ? 3000 : false),
  })
  const all = query.data?.rows ?? []
  const mode = selectedMode ?? MODES.find(([id]) => all.some((row) => row.kind === id))?.[0] ?? 'premier'
  const modeRows = all.filter((row) => row.kind === mode)
  const maps = [...new Set(modeRows.filter((row) => row.type === 12).map((row) => row.map))].sort()
  const map = maps.includes(selectedMap) ? selectedMap : (maps[0] ?? '')
  const faceit = mode === 'faceit'
  const rows = modeRows.filter((row) => faceit || (row.type === 11 ? !maps.length : row.map === map))
  const competitive = rows[0]?.type === 12
  const points = rows.map((row, i) => ({
    ...row,
    i,
    recordedLine: null as number | null,
    missingLine: null as number | null,
  }))
  for (let i = 1; i < points.length; i++) {
    const key = points[i].inferred || points[i - 1].inferred ? 'missingLine' : 'recordedLine'
    points[i][key] = points[i].value
    points[i - 1][key] = points[i - 1].value
  }
  // FACEIT plots the match-time level: one tick per level that occurred
  const ticks = faceit
    ? [...new Set(rows.map((row) => row.value))].sort((a, b) => a - b)
    : axisTicks(
        rows.map((row) => row.value),
        competitive,
      )
  const images = query.data?.rank_images
  const faceitIcons = query.data?.faceit_icons
  const rankLabel = t('col_match_rank', 'Rank')
  const dateLabel = (date?: string) => {
    if (!date) return ''
    const parsed = new Date(date.slice(0, 10) + 'T12:00:00')
    return Number.isNaN(parsed.getTime()) ? date.slice(0, 10) : parsed.toLocaleDateString(language, { day: 'numeric', month: 'short' })
  }
  return (
    <Panel
      className="trend-panel"
      title={rankLabel}
      actions={
        <>
          {maps.length > 0 && (
            <Select scale="sm" aria-label={t('col_map', 'Map')} value={map} onChange={(e) => setMap(e.target.value)}>
              {maps.map((name) => (
                <option key={name} value={name}>
                  {prettyMap(name)}
                </option>
              ))}
            </Select>
          )}
          <Select
            scale="sm"
            aria-label={t('dash_rank_mode', 'Game mode')}
            value={mode}
            onChange={(e) => {
              setMode(e.target.value as Mode)
              setMap('')
            }}
          >
            {MODES.map(([id, key, fallback]) => (
              <option key={id} value={id}>
                {t(key, fallback)}
              </option>
            ))}
          </Select>
        </>
      }
    >
      {query.error && <p className="state-error">{query.error.message}</p>}
      {points.length ? (
        <ResponsiveContainer width="100%" height={300}>
          <LineChart
            data={points}
            margin={{ top: 14, right: 14, bottom: 8, left: 0 }}
            onClick={(state) => {
              const row = points[Number(state?.activeTooltipIndex)]
              if (!row) return
              if (row.demo_id) navigate(`/match/${encodeURIComponent(row.demo_id)}/overview`)
              else if (row.page_url) window.open(row.page_url.replace('{lang}', language), '_blank', 'noopener')
            }}
          >
            <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
            <XAxis
              dataKey="i"
              tickFormatter={(i: number) =>
                // one label per day: several matches of an evening share it
                dateLabel(points[i]?.date) === dateLabel(points[i - 1]?.date) ? '' : dateLabel(points[i]?.date)
              }
              tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              minTickGap={24}
            />
            <YAxis
              width={88}
              ticks={ticks}
              domain={[ticks[0] ?? 0, ticks[ticks.length - 1] ?? 1]}
              tickLine={false}
              axisLine={false}
              tick={({ x, y, payload }) => {
                const value = Number(payload.value)
                const faceitIcon = faceit ? faceitIcons?.[value] : undefined
                return (
                  <foreignObject x={Number(x) - 84} y={Number(y) - 12} width={80} height={24}>
                    <div className="rank-axis-label">
                      {faceitIcon ? (
                        <img
                          className="competitive-rank"
                          src={faceitIcon}
                          alt=""
                          title={value === 0 ? t('faceit_unranked', 'Unranked') : `FACEIT ${value}`}
                        />
                      ) : faceit ? (
                        '—'
                      ) : (
                        <RankDisplay rank={rankAt(competitive ? 12 : 11, value)} rankImages={images} />
                      )}
                    </div>
                  </foreignObject>
                )
              }}
            />
            <Tooltip
              wrapperStyle={{ pointerEvents: 'none' }}
              content={({ active, payload }) => {
                const row = active ? (payload?.[0]?.payload as RankRow | undefined) : undefined
                if (!row) return null
                const faceitIcon = faceit ? faceitIcons?.[row.level ?? row.value] : undefined
                return (
                  <div className="rank-chart-tooltip">
                    <MatchSummary
                      point={{ ...row, demo_id: row.demo_id ?? '', map: prettyMap(row.map), date: row.date.slice(0, 10) }}
                      metricLabel={rankLabel}
                      valueLabel={
                        faceit ? (
                          faceitIcon ? (
                            <img
                              className="competitive-rank"
                              src={faceitIcon}
                              alt=""
                              title={
                                (row.level ?? row.value) === 0
                                  ? t('faceit_unranked', 'Unranked')
                                  : `FACEIT ${row.level ?? row.value}`
                              }
                            />
                          ) : (
                            '—'
                          )
                        ) : (
                          <RankDisplay rank={rankAt(row.type, row.value)} rankImages={images} />
                        )
                      }
                      resultLabel={(result) => t(`result_${result}`, result || '—')}
                      locale={language}
                      variant="timeline"
                    />
                    {row.inferred && <small className="rank-chart-note">{t('dash_rank_carried', 'Last known rank; no update in this demo.')}</small>}
                  </div>
                )
              }}
            />
            <Line
              type="monotone"
              dataKey="missingLine"
              stroke="var(--chart-axis)"
              strokeDasharray="5 4"
              strokeWidth={2}
              dot={false}
              activeDot={false}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="recordedLine"
              stroke="var(--chart-1)"
              strokeWidth={2}
              dot={false}
              activeDot={false}
              isAnimationActive={false}
            />
            <Line
              dataKey="value"
              stroke="none"
              dot={(props) => {
                const row = props.payload as RankRow
                return props.cx == null || props.cy == null ? null : (
                  <circle cx={props.cx} cy={props.cy} r={3} fill={row.inferred ? 'var(--chart-axis)' : 'var(--chart-1)'} />
                )
              }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <p className="empty-state">
          {query.isLoading || query.data?.pending
            ? t('loading_match_ranks', 'Loading ranks…')
            : t('dash_no_rank_data', 'No rank history for this mode.')}
        </p>
      )}
    </Panel>
  )
}
