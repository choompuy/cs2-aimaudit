/** A "?" that says in plain words what a block shows; opens on hover and on focus. */
export function Help({ text }: { text: string }) {
  return (
    <span className="help" tabIndex={0} role="note" aria-label={text} data-tip={text}>
      ?
    </span>
  )
}
