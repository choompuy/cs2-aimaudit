import { Area, AreaChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

/** Kills rise from the middle line, deaths hang below it. */
export function Timing({
  bins,
  kills,
  deaths,
  upName,
  downName,
}: {
  bins: number[]
  kills: number[]
  deaths: number[]
  upName: string
  downName: string
}) {
  const data = bins.slice(0, -1).map((at, i) => ({ at, up: kills[i] ?? 0, down: -(deaths[i] ?? 0) }))
  const top = Math.max(1, ...kills, ...deaths)
  return (
    <div className="timing">
      <b>{upName} ↑</b>
      <ResponsiveContainer width="100%" height={280}>
        <AreaChart data={data} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
          <XAxis dataKey="at" unit="s" tickLine={false} axisLine={false} stroke="var(--chart-axis)" fontSize={11} />
          <YAxis hide domain={[-top, top]} />
          <Tooltip
            contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--border-strong)' }}
            labelFormatter={(at) => `${at}–${Number(at) + 5}s`}
            formatter={(value) => Math.abs(Number(value))}
          />
          <Area dataKey="up" name={upName} stroke="none" fill="var(--accent)" fillOpacity={1} isAnimationActive={false} />
          <Area dataKey="down" name={downName} stroke="none" fill="var(--text-primary)" fillOpacity={0.85} isAnimationActive={false} />
          <ReferenceLine y={0} stroke="var(--surface-1)" strokeWidth={2} />
        </AreaChart>
      </ResponsiveContainer>
      <b>{downName} ↓</b>
    </div>
  )
}
