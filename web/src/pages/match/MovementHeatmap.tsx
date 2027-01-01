import { Help } from '../../components/Help'
import { Icon } from '../../components/Icon'
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../lib/api'
import { type Translate } from '../../lib/i18n'
import { useFilterParams } from '../../lib/params'
import { prettyMap } from './model'
import { Segmented } from './TeamTables'

type Cell = { x: number; y: number; seconds: number; lower: boolean }
type Movement = { cells: Cell[]; seconds: number; radar_uri: string | null; lower_uri?: string | null; radar_size: number }

const fmtShare = (part: number, whole: number) => `${Math.round((part / whole) * 100)}%`

export function MovementHeatmap({ demoId, player, map, t }: { demoId: string; player: string; map: string | null; t: Translate }) {
  const { params } = useFilterParams()
  const [level, setLevel] = useState<'upper' | 'lower'>('upper')
  const [over, setOver] = useState<Cell | null>(null)
  const filters = new URLSearchParams({ player })
  for (const key of ['side', 'round_from', 'round_to']) {
    const value = params.get(key)
    if (value) filters.set(key, value)
  }
  const key = filters.toString()
  const query = useQuery({
    queryKey: ['movement-map', demoId, key],
    queryFn: () => api<Movement>(`/api/matches/${encodeURIComponent(demoId)}/movement-map?${key}`),
  })
  const data = query.data
  const cells = useMemo(() => data?.cells.filter((c) => c.lower === (level === 'lower')) ?? [], [data, level])
  const seconds = cells.reduce((sum, c) => sum + c.seconds, 0)
  const peak = Math.max(0, ...cells.map((c) => c.seconds))
  const time = (s: number) => {
    const rounded = Math.round(s)
    return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, '0')}`
  }
  return (
    <section className="map-view-section">
      {data?.lower_uri && (
        <Segmented
          value={level}
          onChange={setLevel}
          options={[
            ['upper', t('map_upper', 'Upper')],
            ['lower', t('map_lower', 'Lower')],
          ]}
        />
      )}
      {query.isLoading && <div className="state-panel">{t('loading_positions', 'Loading…')}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {data && !data.radar_uri && <div className="state-panel">{t('map_heatmap_unavailable', 'Calibrated map data is unavailable.')}</div>}
      {data?.radar_uri && (
        <div className="map-analysis-layout">
          <div className="radar-frame map-analysis-frame">
            <svg viewBox={`0 0 ${data.radar_size} ${data.radar_size}`} role="img" aria-label={t('map_time_heatmap', 'Time heatmap')}>
              <defs>
                <radialGradient id="movement-heat">
                  <stop offset="0%" stopColor="#ffdc55" stopOpacity=".9" />
                  <stop offset="38%" stopColor="#ff6939" stopOpacity=".65" />
                  <stop offset="75%" stopColor="#dd345f" stopOpacity=".3" />
                  <stop offset="100%" stopColor="#dd345f" stopOpacity="0" />
                </radialGradient>
              </defs>
              <image
                href={level === 'lower' && data.lower_uri ? data.lower_uri : data.radar_uri}
                width={data.radar_size}
                height={data.radar_size}
                preserveAspectRatio="none"
              />
              {cells.map((c) => (
                <circle
                  key={`${c.x}-${c.y}`}
                  cx={c.x}
                  cy={c.y}
                  r={data.radar_size * 0.024}
                  fill="url(#movement-heat)"
                  opacity={peak ? 0.72 * Math.sqrt(c.seconds / peak) : 0}
                  onPointerEnter={() => setOver(c)}
                  onPointerLeave={() => setOver(null)}
                />
              ))}
              {over && <circle className="heat-ring" cx={over.x} cy={over.y} r={data.radar_size * 0.024} />}
            </svg>
            <div className="map-overlay map-key">
              <span>
                <Icon name="clock" size={12} />
                {map ? prettyMap(map) : ''} · {time(seconds)}
              </span>
              <Help
                text={t(
                  'map_time_help',
                  'Where you stood while alive, sampled four times a second: the brighter the spot, the longer you were there. Point at a spot for the time. Side and round filters apply.',
                )}
              />
            </div>
          </div>
          <aside className="panel map-side-panel map-detail-panel">
            <div className="heat-readout" aria-live="polite">
              <b>
                <Icon name="clock" size={18} />
                {over ? time(over.seconds) : time(peak)}
              </b>
              <span>{over ? t('map_time_here', 'spent at this spot') : t('map_peak_cell', 'longest at one spot')}</span>
              {seconds > 0 && <small>{fmtShare(over ? over.seconds : peak, seconds)}</small>}
            </div>
            <div className="heatmap-scale" />
            <div className="heatmap-scale-labels">
              <span>{t('map_less', 'Less')}</span>
              <span>{t('map_more', 'More')}</span>
            </div>
            {!cells.length && <p>{t('map_no_data', 'No data')}</p>}
          </aside>
        </div>
      )}
    </section>
  )
}
