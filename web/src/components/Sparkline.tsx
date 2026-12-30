import { Button } from './Controls'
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

  const coords = sparkCoords(valid.map((point) => point.value as number))
  const latest = valid[valid.length - 1]
  const selected = hover ? valid[hover.index] : latest
  const pickIndex = (clientX: number, bounds: DOMRect) =>
    Math.round(Math.max(0, Math.min(1, (clientX - bounds.left) / bounds.width)) * (valid.length - 1))

  return (
    <>
      <Button
        variant="unstyled"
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
        <SparkSvg coords={coords} ids={valid.map((point) => point.demo_id)} />
        <span className="metric-spark-expand" aria-hidden="true">
          ⤢
        </span>
      </Button>
      {hover && (
        <FloatingSummary
          point={selected}
          anchor={hover}
          metricLabel={metricLabel}
          valueLabel={formatValue(selected.value)}
          resultLabel={resultLabel}
          locale={locale}
        />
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

type Coord = { x: number; y: number }

// the polyline's points inside the box; one value sits in the middle
function sparkCoords(values: number[]): Coord[] {
  const min = Math.min(...values),
    span = Math.max(...values) - min || 1,
    pad = 3
  return values.map((value, i) => ({
    x: values.length === 1 ? WIDTH / 2 : 2 + (i / (values.length - 1)) * (WIDTH - 4),
    y: values.length === 1 ? HEIGHT / 2 : HEIGHT - pad - ((value - min) / span) * (HEIGHT - 2 * pad),
  }))
}

const f = (n: number) => n.toFixed(1)

// Catmull-Rom through the points as cubic beziers: smooth, still through every dot
function smoothPath(coords: Coord[]): string {
  if (coords.length < 3) return `M${coords.map(({ x, y }) => `${f(x)} ${f(y)}`).join('L')}`
  let d = `M${f(coords[0].x)} ${f(coords[0].y)}`
  for (let i = 0; i < coords.length - 1; i++) {
    const p0 = coords[Math.max(0, i - 1)],
      p1 = coords[i],
      p2 = coords[i + 1],
      p3 = coords[Math.min(coords.length - 1, i + 2)]
    d += `C${f(p1.x + (p2.x - p0.x) / 6)} ${f(p1.y + (p2.y - p0.y) / 6)} ${f(p2.x - (p3.x - p1.x) / 6)} ${f(p2.y - (p3.y - p1.y) / 6)} ${f(p2.x)} ${f(p2.y)}`
  }
  return d
}

function SparkSvg({ coords, ids }: { coords: Coord[]; ids: string[] }) {
  return (
    <svg width={WIDTH} height={HEIGHT} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} aria-hidden="true">
      {coords.length > 1 && (
        <path
          d={smoothPath(coords)}
          fill="none"
          stroke="var(--spark-color, var(--chart-1))"
          strokeWidth={1.8}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
      {coords.map(({ x, y }, index) => (
        <circle key={`${ids[index]}-${index}`} cx={x} cy={y} r={2} fill="var(--spark-color, var(--chart-1))" />
      ))}
    </svg>
  )
}

// the value card that follows the pointer over a sparkline
function FloatingSummary({
  point,
  anchor,
  metricLabel,
  valueLabel,
  resultLabel,
  locale,
}: {
  point: SparkPoint
  anchor: { left: number; top: number }
  metricLabel: string
  valueLabel: string
  resultLabel: (result: string) => string
  locale: string
}) {
  return createPortal(
    <MatchSummary
      point={point}
      metricLabel={metricLabel}
      valueLabel={valueLabel}
      resultLabel={resultLabel}
      locale={locale}
      variant="float"
      style={{
        left: Math.max(8, Math.min(window.innerWidth - 220, anchor.left - 184)),
        top: Math.max(8, Math.min(window.innerHeight - 116, anchor.top + 4)),
      }}
    />,
    document.body,
  )
}
