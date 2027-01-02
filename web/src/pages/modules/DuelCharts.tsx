import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

/** One accent and greys: the shape carries the meaning, not the colour. */
const MAIN = 'var(--accent)'
const REST = 'var(--context)'
const AXIS = { stroke: 'var(--chart-axis)', fontSize: 11, tickLine: false, axisLine: false } as const
const TOOLTIP = {
  contentStyle: { background: 'var(--surface-2)', border: '1px solid var(--border-strong)', borderRadius: 8, fontSize: 12 },
  itemStyle: { color: 'var(--text-primary)' },
  labelStyle: { color: 'var(--text-muted)' },
  cursor: { fill: 'var(--surface-2)', stroke: 'var(--border-strong)' },
} as const

/** A ring with the share in the middle. */
export function Donut({ value, label, size = 150 }: { value: number | null; label: string; size?: number }) {
  const share = value ?? 0
  return (
    <div className="duo-donut" style={{ height: size }} role="img" aria-label={`${label}: ${value == null ? '—' : `${Math.round(share)}%`}`}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={[
              { value: share, fill: MAIN },
              { value: 100 - share, fill: 'var(--surface-2)' },
            ]}
            dataKey="value"
            innerRadius="76%"
            outerRadius="100%"
            startAngle={90}
            endAngle={-270}
            stroke="none"
            isAnimationActive={false}
          />
        </PieChart>
      </ResponsiveContainer>
      <strong>{value == null ? '—' : `${Math.round(share)}%`}</strong>
    </div>
  )
}

/** How many duels fall into each step of a value. */
export function Spread({ values, step, unit, name, marks = [] }: { values: number[]; step: number; unit: string; name: string; marks?: number[] }) {
  // the long tail is folded into the last step
  const sorted = [...values].sort((a, b) => a - b)
  const top = sorted[Math.floor(sorted.length * 0.98)] ?? 0
  const size = Math.max(1, Math.ceil(top / step) + 1)
  const data = Array.from({ length: size }, (_, i) => ({ at: Math.round(i * step), n: 0 }))
  for (const value of values) data[Math.max(0, Math.min(size - 1, Math.floor(value / step)))].n += 1
  return (
    <ResponsiveContainer width="100%" height={200}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="at" type="number" domain={[0, 'dataMax']} unit={unit} {...AXIS} />
        <YAxis allowDecimals={false} {...AXIS} />
        <Tooltip {...TOOLTIP} labelFormatter={(at) => `${at}–${Number(at) + step}${unit}`} />
        {marks.map((mark) => (
          <ReferenceLine key={mark} x={mark} stroke={REST} strokeDasharray="4 4" />
        ))}
        <Area type="monotone" dataKey="n" name={name} stroke={MAIN} fill={MAIN} fillOpacity={0.18} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

/** Duels as columns, the win rate as a line over them. */
export function RateByStep({ data, count, rate }: { data: { label: string; n: number; wr: number | null }[]; count: string; rate: string }) {
  return (
    <ResponsiveContainer width="100%" height={230}>
      <ComposedChart data={data} margin={{ top: 8, right: -12, left: -20, bottom: 0 }}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis yAxisId="n" allowDecimals={false} {...AXIS} />
        <YAxis yAxisId="wr" orientation="right" domain={[0, 100]} unit="%" {...AXIS} />
        <Tooltip {...TOOLTIP} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar yAxisId="n" dataKey="n" name={count} fill={REST} fillOpacity={0.45} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        <Line yAxisId="wr" dataKey="wr" name={rate} stroke={MAIN} strokeWidth={2} dot={{ r: 3 }} unit="%" isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

export function NearAlone({
  data,
  near,
  alone,
}: {
  data: { label: string; near: number | null; alone: number | null }[]
  near: string
  alone: string
}) {
  return (
    <ResponsiveContainer width="100%" height={230}>
      <BarChart data={data} margin={{ top: 8, right: 0, left: -20, bottom: 0 }}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis domain={[0, 100]} unit="%" {...AXIS} />
        <Tooltip {...TOOLTIP} formatter={(value) => `${Math.round(Number(value))}%`} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="near" name={near} fill={MAIN} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        <Bar dataKey="alone" name={alone} fill={REST} radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}
