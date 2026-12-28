export function FaceitBadge({ level, icons }: { level: number; icons?: Record<number, string> }) {
  const icon = icons?.[level]
  return (
    <span className="faceit-cell" title={`FACEIT level ${level}`}>
      {icon && <img src={icon} alt="" />}
      {level === 0 ? '—' : `${level}`}
    </span>
  )
}
