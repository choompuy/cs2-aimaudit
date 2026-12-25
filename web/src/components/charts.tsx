import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'

/** Recharts charts using the shared theme tokens, quiet axes, and readable tooltips. */

const AXIS = { stroke: 'var(--chart-axis)', fontSize: 10, tickLine: false, axisLine: false } as const
const TOOLTIP = {
  contentStyle: {
    background: 'var(--surface-2)',
    border: '1px solid var(--border-strong)',
    borderRadius: 8,
    fontSize: 12,
    color: 'var(--text-primary)',
  },
  itemStyle: { color: 'var(--text-primary)' },
  labelStyle: { color: 'var(--text-muted)' },
  cursor: { stroke: 'var(--border-strong)', fill: 'var(--surface-hover)' },
} as const

interface TrendPoint {
  value: number | null
  roll?: number | null
  label?: string
  demoId?: string
  result?: string
}

/** A tiny line, no axes: the shape of a tile's history. */
/** Match-by-match values (thin, muted) under their rolling average (2px). */
export function TrendChart({
  points,
  format,
  height = 96,
  valueName,
  rollName,
  onPointClick,
  reference,
}: {
  /** a dashed line to read the values against */
  reference?: number
  points: TrendPoint[]
  format: (v: number) => string
  height?: number
  valueName: string
  rollName: string
  onPointClick?: (demoId: string) => void
}) {
  const data = points.map((p, i) => ({
    i: i + 1,
    label: p.label ?? `#${i + 1}`,
    value: p.value,
    roll: p.roll ?? null,
    demoId: p.demoId,
    result: p.result,
  }))
  const hasRoll = data.some((d) => d.roll != null)
  const pointDot = ({ cx, cy, payload }: { cx?: number; cy?: number; payload?: { demoId?: string; result?: string } }) => {
    const fill = payload?.result === 'win' ? 'var(--result-win)' : payload?.result === 'loss' ? 'var(--result-loss)' : 'var(--chart-axis)'
    if (cx == null || cy == null) return null
    const demoId = payload?.demoId
    const target = demoId ? `/match/${encodeURIComponent(demoId)}/overview` : null
    const dot = (
      <>
        <circle cx={cx} cy={cy} r={8} fill="transparent" />
        <circle cx={cx} cy={cy} r={3} fill={fill} stroke="var(--surface-1)" strokeWidth={0.75} pointerEvents="none" />
      </>
    )
    return target && onPointClick ? (
      <Link to={target} aria-label={`Open match ${payload?.demoId}`} data-demo-id={demoId} style={{ cursor: 'pointer' }}>
        {dot}
      </Link>
    ) : (
      <g>{dot}</g>
    )
  }
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart
        data={data}
        margin={{ top: 6, right: 6, bottom: 0, left: 0 }}
        style={{ cursor: onPointClick ? 'pointer' : undefined }}
        onClick={(state) => {
          const index = typeof state?.activeTooltipIndex === 'number' ? state.activeTooltipIndex : -1
          const demoId = data[index]?.demoId
          if (typeof demoId === 'string') onPointClick?.(demoId)
        }}
      >
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        {reference != null && <ReferenceLine y={reference} stroke="var(--border-strong)" strokeDasharray="4 3" />}
        <XAxis dataKey="i" hide />
        <YAxis {...AXIS} width={48} domain={['auto', 'auto']} tickFormatter={(v: number) => format(v)} tickCount={3} />
        <Tooltip
          {...TOOLTIP}
          wrapperStyle={{ pointerEvents: 'none' }}
          labelFormatter={(_: unknown, items) => String(items?.[0]?.payload?.label ?? '')}
          formatter={(v) => (typeof v === 'number' ? format(v) : '—')}
        />
        <Line
          type="monotone"
          dataKey="value"
          name={valueName}
          stroke="var(--chart-axis)"
          strokeWidth={1}
          strokeOpacity={0.7}
          dot={pointDot}
          activeDot={pointDot}
          connectNulls
          isAnimationActive={false}
        />
        {hasRoll && (
          <Line
            type="monotone"
            dataKey="roll"
            name={rollName}
            stroke="var(--chart-1)"
            strokeWidth={2}
            dot={false}
            activeDot={pointDot}
            connectNulls
            isAnimationActive={false}
          />
        )}
      </LineChart>
    </ResponsiveContainer>
  )
}
