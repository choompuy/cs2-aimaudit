/** Matches per 0.1 of rating, on a 0-2 scale shared by all maps. */
export function RatingBars({ values, label, hint }: { values: number[]; label: string; hint: string }) {
  const bins = Array.from({ length: 20 }, () => 0)
  for (const value of values) bins[Math.max(0, Math.min(19, Math.floor(value * 10 + 1e-9)))] += 1
  const top = Math.max(1, ...bins)
  return (
    <figure className="rating-bars">
      <figcaption>
        <b>{label}</b>
        <span>{hint}</span>
      </figcaption>
      <div>
        {bins.map((count, i) => (
          <i
            key={i}
            className={i < 9 ? 'low' : i >= 11 ? 'high' : undefined}
            style={{ height: `${(count / top) * 100}%` }}
            title={`${(i / 10).toFixed(1)}${i === 19 ? '+' : `–${((i + 1) / 10).toFixed(1)}`}: ${count}`}
          />
        ))}
      </div>
      <p aria-hidden="true">
        <span>0</span>
        <span>1.0</span>
        <span>2.0+</span>
      </p>
    </figure>
  )
}
