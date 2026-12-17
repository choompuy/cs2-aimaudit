import { createPortal } from 'react-dom'
import { lazy, Suspense, useRef, useState } from 'react'
import { MatchSummary } from './MatchSummary'

const MetricChartDialog = lazy(() => import('./MetricChartDialog'))
const WIDTH = 76
const HEIGHT = 28

export interface SparkPoint {
  value: number | null
  demo_id: string
  map: string
  date: string
  result: string
  score: [number, number] | null
}

export function Sparkline({
  points,
  openChartLabel,
  openMatchLabel,
  metricLabel,
  formatValue,
  resultLabel,
  locale,
  closeLabel,
  helpText,
  detailText,
  matchesLabel,
}: {
  points: SparkPoint[]
  openChartLabel: string
  openMatchLabel: string
  metricLabel: string
  formatValue: (value: number | null) => string
  resultLabel: (result: string) => string
  locale: string
  closeLabel: string
  helpText: string
  detailText?: string
  matchesLabel: string
}) {
  const [expanded, setExpanded] = useState(false)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const [hover, setHover] = useState<{ index: number; left: number; top: number } | null>(null)
  const valid = points.filter((point) => point.value != null && Number.isFinite(point.value) && point.demo_id)
  if (!valid.length) return <span className="metric-spark-placeholder" style={{ width: WIDTH, height: HEIGHT }} />

  const values = valid.map((point) => point.value as number)
  const min = Math.min(...values),
    span = Math.max(...values) - min || 1,
    pad = 3
  const coords = values.map((value, i) => ({
    x: values.length === 1 ? WIDTH / 2 : 2 + (i / (values.length - 1)) * (WIDTH - 4),
    y: values.length === 1 ? HEIGHT / 2 : HEIGHT - pad - ((value - min) / span) * (HEIGHT - 2 * pad),
  }))
  const latest = valid[valid.length - 1]
  const selected = hover ? valid[hover.index] : latest
  const pickIndex = (clientX: number, bounds: DOMRect) =>
    Math.round(Math.max(0, Math.min(1, (clientX - bounds.left) / bounds.width)) * (valid.length - 1))

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="metric-spark-link"
        aria-label={`${openChartLabel}: ${metricLabel}`}
        aria-haspopup="dialog"
        onPointerMove={(event) => {
          const bounds = event.currentTarget.querySelector('svg')?.getBoundingClientRect()
          if (!bounds) return
          const anchor = event.currentTarget.getBoundingClientRect()
          setHover({ index: pickIndex(event.clientX, bounds), left: anchor.left, top: anchor.bottom })
        }}
        onPointerLeave={() => setHover(null)}
        onClick={() => setExpanded(true)}
      >
        <svg width={WIDTH} height={HEIGHT} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} aria-hidden="true">
          {coords.length > 1 && (
            <polyline
              points={coords.map(({ x, y }) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ')}
              fill="none"
              stroke="var(--spark-color, var(--chart-1))"
              strokeWidth={1.8}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}
          {coords.map(({ x, y }, index) => (
            <circle key={`${valid[index].demo_id}-${index}`} cx={x} cy={y} r={2} fill="var(--spark-color, var(--chart-1))" />
          ))}
        </svg>
        <span className="metric-spark-expand" aria-hidden="true">
          ⤢
        </span>
      </button>
      {hover &&
        createPortal(
          <MatchSummary
            point={selected}
            metricLabel={metricLabel}
            valueLabel={formatValue(selected.value)}
            resultLabel={resultLabel}
            locale={locale}
            variant="float"
            style={{
              left: Math.max(8, Math.min(window.innerWidth - 220, hover.left - 184)),
              top: Math.max(8, Math.min(window.innerHeight - 116, hover.top + 4)),
            }}
          />,
          document.body,
        )}
      {expanded && (
        <Suspense fallback={null}>
          <MetricChartDialog
            points={valid}
            initialIndex={hover?.index ?? valid.length - 1}
            metricLabel={metricLabel}
            formatValue={formatValue}
            resultLabel={resultLabel}
            locale={locale}
            openLabel={openMatchLabel}
            closeLabel={closeLabel}
            helpText={helpText}
            detailText={detailText}
            matchesLabel={matchesLabel}
            onClose={() => {
              setExpanded(false)
              requestAnimationFrame(() => triggerRef.current?.focus())
            }}
          />
        </Suspense>
      )}
    </>
  )
}
