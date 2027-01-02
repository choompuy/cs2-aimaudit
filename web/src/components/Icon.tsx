import { GameIcon } from './GameIcon'
import { useGameIcons } from '../lib/gameIcons'

export type IconName =
  | 'crosshair'
  | 'clock'
  | 'skull'
  | 'plus'
  | 'minus'
  | 'rotate-ccw'
  | 'arrow-left'
  | 'play'
  | 'chevron-right'
  | 'map-pin'
  | 'ruler'
  | 'shield'
  | 'side-ct'
  | 'side-t'
  | 'hash'
  | 'x'
  | 'sort-up'
  | 'sort-down'
  | 'trending-up'
  | 'trending-down'
  | 'link'

/** Icon name -> the CS2 icon key (ui/icons.py UI_ICON_KEYS) and an optional mirror. */
const CS2: Record<IconName, { key: string; flip?: 'x' | 'y' }> = {
  crosshair: { key: 'crosshair_circle' },
  clock: { key: 'clock' },
  skull: { key: 'skull' },
  plus: { key: 'plus2' },
  minus: { key: 'round_hash' },
  'rotate-ccw': { key: 'undo' },
  'arrow-left': { key: 'back' },
  play: { key: 'play' },
  'chevron-right': { key: 'chevron', flip: 'x' },
  'map-pin': { key: 'inposition' },
  ruler: { key: 'chatwheel_spreadout' },
  shield: { key: 'shield' },
  'side-ct': { key: 'ct_logo' },
  'side-t': { key: 't_logo' },
  hash: { key: 'hourglass' },
  x: { key: 'exit' },
  'sort-up': { key: 'arrow_head', flip: 'y' },
  'sort-down': { key: 'arrow_head' },
  'trending-up': { key: 'arrow_head', flip: 'y' },
  'trending-down': { key: 'arrow_head' },
  link: { key: 'link' },
}

export function Icon({ name, size = 16, square }: { name: IconName; size?: number; square?: boolean }) {
  const icons = useGameIcons().data
  const cs2 = CS2[name]
  const game = cs2 ? icons?.[cs2.key] : undefined
  if (!game) return null
  return <GameIcon icon={game} size={size} flip={cs2.flip} square={square} />
}
