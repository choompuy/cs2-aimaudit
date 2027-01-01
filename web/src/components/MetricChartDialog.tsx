import { Button } from './Controls'
import { useEffect, useRef, useState, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MatchSummary } from './MatchSummary'
import { Icon } from './Icon'
import type { SparkPoint } from './Sparkline'

interface ChartPoint extends SparkPoint {
  index: number
  tick: string
}

// the dialog owns the page while it is open: no body scroll, Escape closes, focus on close
function useModalChrome(onClose: () => void, closeRef: RefObject<HTMLButtonElement | null>) {
  useEffect(() => {
    const oldOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    const keydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', keydown)
    return () => {
      document.body.style.overflow = oldOverflow
      document.removeEventListener('keydown', keydown)
    }
  }, [onClose, closeRef])
}

// scrolls the match timeline so the selected match sits in the middle, eased
function useCenteredScroll(listRef: RefObject<HTMLDivElement | null>, selectedIndex: number) {
  useEffect(() => {
    const list = listRef.current
    const item = list?.querySelector<HTMLElement>(`[data-match-index="${selectedIndex}"]`)
    if (!list || !item) return
    const listRect = list.getBoundingClientRect()
    const itemRect = item.getBoundingClientRect()
    const from = list.scrollLeft
    const to = Math.max(
      0,
      Math.min(list.scrollWidth - list.clientWidth, from + itemRect.left - listRect.left - (list.clientWidth - itemRect.width) / 2),
    )
    const start = performance.now()
    let frame = 0
    const animate = (now: number) => {
      const progress = Math.min(1, (now - start) / 420)
      const eased = 1 - (1 - progress) ** 3
      list.scrollLeft = from + (to - from) * eased
      if (progress < 1) frame = requestAnimationFrame(animate)
    }
    frame = requestAnimationFrame(animate)
    return () => cancelAnimationFrame(frame)
  }, [listRef, selectedIndex])
}

function DialogChart({
  data,
  selectedIndex,
  metricLabel,
  formatValue,
  resultLabel,
  locale,
}: {
  data: ChartPoint[]
  selectedIndex: number
  metricLabel: string
  formatValue: (value: number | null) => string
  resultLabel: (result: string) => string
  locale: string
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 12, right: 16, bottom: 10, left: 2 }}>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis
          dataKey="tick"
          tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
          tickLine={false}
          axisLine={false}
          minTickGap={22}
          interval="preserveStartEnd"
        />
        <YAxis
          width={56}
          tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
          tickLine={false}
          axisLine={false}
          domain={['auto', 'auto']}
          tickCount={5}
          tickFormatter={(value: number) => formatValue(value)}
        />
        <Tooltip
          cursor={{ stroke: 'var(--border-strong)', fill: 'var(--surface-hover)' }}
          wrapperStyle={{ pointerEvents: 'none' }}
          content={({ active, payload }) => {
            const point = active ? (payload?.[0]?.payload as ChartPoint | undefined) : undefined
            return point ? (
              <MatchSummary
                point={point}
                metricLabel={metricLabel}
                valueLabel={formatValue(point.value)}
                resultLabel={resultLabel}
                locale={locale}
                variant="chart"
              />
            ) : null
          }}
        />
        <Line
          type="monotone"
          dataKey="value"
          name={metricLabel}
          stroke="var(--spark-color, var(--chart-1))"
          strokeWidth={2.5}
          dot={(props) => {
            if (props.cx == null || props.cy == null) return null
            const pointIndex = (props.payload as ChartPoint | undefined)?.index
            const chosen = pointIndex === selectedIndex
            return (
              <g>
                {chosen && <circle cx={props.cx} cy={props.cy} r={10} fill="var(--secondary)" fillOpacity={0.28} />}
                <circle
                  cx={props.cx}
                  cy={props.cy}
                  r={chosen ? 6 : 3.5}
                  fill={chosen ? 'var(--secondary)' : 'var(--spark-color, var(--chart-1))'}
                  stroke="var(--surface-1)"
                  strokeWidth={chosen ? 2 : 1.5}
                />
              </g>
            )
          }}
          activeDot={{ r: 8, stroke: 'var(--surface-1)', strokeWidth: 2 }}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  )
}

/** The match under a click at `clientX` on the chart, from the plot area's width; null without a chart. */
export function matchAtX(chart: HTMLElement | null, clientX: number, count: number): number | null {
  const bounds = chart?.querySelector<SVGSVGElement>('.recharts-surface')?.getBoundingClientRect()
  if (!bounds || count < 1) return null
  const plotLeft = 58
  const plotRight = 16
  const step = (bounds.width - plotLeft - plotRight) / count
  const index = Math.round((clientX - bounds.left - plotLeft - step / 2) / step)
  return Math.max(0, Math.min(count - 1, index))
}

function DialogHeader({
  metricLabel,
  matchesLabel,
  closeLabel,
  closeRef,
  onClose,
}: {
  metricLabel: string
  matchesLabel: string
  closeLabel: string
  closeRef: React.RefObject<HTMLButtonElement | null>
  onClose: () => void
}) {
  return (
    <header className="metric-dialog-head">
      <div>
        <span className="eyebrow">{matchesLabel}</span>
        <h2 id="metric-dialog-title">{metricLabel}</h2>
      </div>
      <Button variant="unstyled" ref={closeRef} type="button" className="metric-dialog-close" onClick={onClose} aria-label={closeLabel}>
        <Icon name="x" size={14} />
      </Button>
    </header>
  )
}

function MatchTimeline({
  ref,
  data,
  selectedIndex,
  onSelect,
  metricLabel,
  formatValue,
  resultLabel,
  locale,
  matchesLabel,
}: {
  ref: React.RefObject<HTMLDivElement | null>
  data: ChartPoint[]
  selectedIndex: number
  onSelect: (index: number) => void
  metricLabel: string
  formatValue: (value: number | null) => string
  resultLabel: (result: string) => string
  locale: string
  matchesLabel: string
}) {
  return (
    <div ref={ref} className="metric-timeline" aria-label={matchesLabel}>
      {data.map((point, index) => (
        <Button
          variant="unstyled"
          key={`${point.demo_id}-${index}`}
          data-match-index={index}
          type="button"
          className={`metric-timeline-item${index === selectedIndex ? ' selected' : ''}`}
          onClick={() => onSelect(index)}
          aria-pressed={index === selectedIndex}
        >
          <MatchSummary
            point={point}
            metricLabel={metricLabel}
            valueLabel={formatValue(point.value)}
            resultLabel={resultLabel}
            locale={locale}
            variant="timeline"
          />
        </Button>
      ))}
    </div>
  )
}

export default function MetricChartDialog({
  points,
  initialIndex,
  metricLabel,
  formatValue,
  resultLabel,
  locale,
  openLabel,
  closeLabel,
  helpText,
  detailText,
  matchesLabel,
  onClose,
}: {
  points: SparkPoint[]
  initialIndex: number
  metricLabel: string
  formatValue: (value: number | null) => string
  resultLabel: (result: string) => string
  locale: string
  openLabel: string
  closeLabel: string
  helpText: string
  detailText?: string
  matchesLabel: string
  onClose: () => void
}) {
  const navigate = useNavigate()
  const closeRef = useRef<HTMLButtonElement>(null)
  const timelineRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<HTMLDivElement>(null)
  const [selectedIndex, setSelectedIndex] = useState(initialIndex)
  const data: ChartPoint[] = points.map((point, index) => {
    const date = point.date ? new Date(`${point.date}T00:00:00`).toLocaleDateString(locale, { month: 'short', day: 'numeric' }) : ''
    return { ...point, index, tick: date || `#${index + 1}` }
  })
  const selected = data[selectedIndex] ?? data[data.length - 1]

  useModalChrome(onClose, closeRef)
  useCenteredScroll(timelineRef, selectedIndex)

  if (!selected) return null
  const openMatch = () => navigate(`/match/${encodeURIComponent(selected.demo_id)}/overview`)
  const chartData = data.map((point) => ({ ...point, value: point.value }))
  const selectByChartX = (event: React.MouseEvent<HTMLDivElement>) => {
    const index = matchAtX(chartRef.current, event.clientX, data.length)
    if (index !== null) setSelectedIndex(index)
  }

  return createPortal(
    <div
      className="metric-dialog-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <section className="metric-dialog" role="dialog" aria-modal="true" aria-labelledby="metric-dialog-title" aria-describedby="metric-dialog-help">
        <DialogHeader metricLabel={metricLabel} matchesLabel={matchesLabel} closeLabel={closeLabel} closeRef={closeRef} onClose={onClose} />
        <div className="metric-dialog-copy">
          {detailText && <p className="metric-dialog-description">{detailText}</p>}
          <p id="metric-dialog-help" className="metric-dialog-help">
            {helpText}
          </p>
        </div>
        <div ref={chartRef} className="metric-dialog-chart" onClick={selectByChartX}>
          <DialogChart
            data={chartData}
            selectedIndex={selectedIndex}
            metricLabel={metricLabel}
            formatValue={formatValue}
            resultLabel={resultLabel}
            locale={locale}
          />
        </div>
        <MatchTimeline
          ref={timelineRef}
          data={data}
          selectedIndex={selectedIndex}
          onSelect={setSelectedIndex}
          metricLabel={metricLabel}
          formatValue={formatValue}
          resultLabel={resultLabel}
          locale={locale}
          matchesLabel={matchesLabel}
        />
        <footer className="metric-dialog-selection">
          <Button variant="primary" type="button" className="primary-action" onClick={openMatch}>
            {openLabel} <span aria-hidden="true">↗</span>
          </Button>
        </footer>
      </section>
    </div>,
    document.body,
  )
}
