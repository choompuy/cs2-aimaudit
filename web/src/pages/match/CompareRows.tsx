export interface CompareRow {
  key: string
  label: string
  a: number
  b: number
  textA: string
  textB: string
  /** which side did better, when one number is better than the other */
  better?: 'a' | 'b' | null
}

/** Two sides, one split bar per number. */
export function CompareRows({ rows }: { rows: CompareRow[] }) {
  return (
    <ul>
      {rows.map((row) => (
        <li key={row.key}>
          <b className={row.better === 'a' ? 'up' : undefined}>{row.textA}</b>
          <span>{row.label}</span>
          <b className={row.better === 'b' ? 'up' : undefined}>{row.textB}</b>
          <div className="split-bar" aria-hidden="true">
            <i style={{ flexGrow: row.a || 0.001 }} />
            <i style={{ flexGrow: row.b || 0.001 }} />
          </div>
        </li>
      ))}
    </ul>
  )
}
