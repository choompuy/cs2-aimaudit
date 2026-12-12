import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

/** Recharts on the theme tokens: one hue per chart (the palette is muted by design and is
 * not a categorical set), recessive grid and axes, a tooltip on every mark. */

const AXIS = { stroke: "var(--chart-axis)", fontSize: 10, tickLine: false, axisLine: false } as const;
const TOOLTIP = {
  contentStyle: { background: "var(--surface-2)", border: "1px solid var(--border-strong)", borderRadius: 8, fontSize: 12, color: "var(--text-primary)" },
  itemStyle: { color: "var(--text-primary)" },
  labelStyle: { color: "var(--text-muted)" },
  cursor: { stroke: "var(--border-strong)", fill: "var(--surface-hover)" },
} as const;

export interface TrendPoint { value: number | null; roll?: number | null; label?: string }

/** A tiny line, no axes: the shape of a tile's history. */
/** Match-by-match values (thin, muted) under their rolling average (2px). */
export function TrendChart({ points, format, height = 96, valueName, rollName }: { points: TrendPoint[]; format: (v: number) => string; height?: number; valueName: string; rollName: string }) {
  const data = points.map((p, i) => ({ i: i + 1, label: p.label ?? `#${i + 1}`, value: p.value, roll: p.roll ?? null }));
  const hasRoll = data.some((d) => d.roll != null);
  return <ResponsiveContainer width="100%" height={height}>
    <LineChart data={data} margin={{ top: 6, right: 6, bottom: 0, left: 0 }}>
      <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
      <XAxis dataKey="i" hide />
      <YAxis {...AXIS} width={34} domain={["auto", "auto"]} tickFormatter={(v: number) => format(v)} tickCount={3} />
      <Tooltip {...TOOLTIP} labelFormatter={(_: unknown, items) => String(items?.[0]?.payload?.label ?? "")} formatter={(v) => (typeof v === "number" ? format(v) : "—")} />
      <Line dataKey="value" name={valueName} stroke="var(--chart-axis)" strokeWidth={1} strokeOpacity={0.7} dot={{ r: 2, strokeWidth: 0, fill: "var(--chart-axis)" }} activeDot={{ r: 4 }} connectNulls isAnimationActive={false} />
      {hasRoll && <Line dataKey="roll" name={rollName} stroke="var(--chart-1)" strokeWidth={2} dot={false} activeDot={{ r: 4 }} connectNulls isAnimationActive={false} />}
    </LineChart>
  </ResponsiveContainer>;
}
