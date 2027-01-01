import type { CSSProperties } from 'react'
import type { GameIcon } from '../lib/gameIcons'

/**
 * A CS2 interface icon as an alpha mask tinted by the text colour (the same
 * trick as .weapon-icon / .rr-ico): the file's own fill never matters.
 * `size` is the height; wide glyphs (<<, link arrows) keep their aspect.
 */
export function GameIcon({
  icon,
  size = 16,
  flip,
  square,
}: {
  icon?: GameIcon
  size?: number
  flip?: 'x' | 'y'
  /** fixed size×size box (the mask letterboxes) - for slots that must not shift layout */
  square?: boolean
}) {
  if (!icon) return null
  const ar = icon[1] && icon[2] ? icon[1] / icon[2] : 1
  const w = square ? size : Math.round(size * Math.min(ar, 2) * 10) / 10
  return (
    <span
      aria-hidden="true"
      className="game-icon"
      style={
        {
          width: w,
          height: size,
          '--ico': `url("${icon[0]}")`,
          transform: flip ? `scale${flip === 'x' ? 'X' : 'Y'}(-1)` : undefined,
        } as CSSProperties
      }
    />
  )
}
