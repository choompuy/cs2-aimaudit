import { GameIcon } from './GameIcon'
import { useGameIcons } from '../lib/gameIcons'

/** An "i" that says in plain words what a block shows; opens on hover and on focus. */
export function Help({ text }: { text: string }) {
  const icon = useGameIcons().data?.info_i
  return (
    <span className={'help' + (icon ? ' has-icon' : '')} tabIndex={0} role="note" aria-label={text} data-tip={text}>
      {icon ? <GameIcon icon={icon} size={14} square /> : '?'}
    </span>
  )
}
