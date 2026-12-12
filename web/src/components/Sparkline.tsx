/** A tiny inline trend line. Plain SVG on purpose: the dashboard home stays free of
 * the charting library, which loads only with the pages that draw full charts. */
export function Sparkline({ values, width = 72, height = 26 }: { values: number[]; width?: number; height?: number }) {
  if (values.length < 2) return <span style={{ width, height }} />;
  const min = Math.min(...values), span = Math.max(...values) - min || 1, pad = 3;
  const points = values.map((v, i) => `${(2 + (i / (values.length - 1)) * (width - 4)).toFixed(1)},${(height - pad - ((v - min) / span) * (height - 2 * pad)).toFixed(1)}`).join(" ");
  return <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
    <polyline points={points} fill="none" stroke="var(--chart-1)" strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" />
  </svg>;
}
