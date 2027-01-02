/** Sharp triangles, each with its number in a circle above. */
export function Peaks({ items }: { items: { label: string; value: number; title?: string }[] }) {
  const top = Math.max(1, ...items.map((item) => item.value))
  return (
    <ul className="peaks">
      {items.map((item) => (
        <li key={item.label} title={item.title}>
          <b>{item.value}</b>
          <div aria-hidden="true">
            <i style={{ height: `${(item.value / top) * 100}%` }} />
          </div>
          <span>{item.label}</span>
        </li>
      ))}
    </ul>
  )
}
