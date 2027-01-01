import { GameIcon } from './GameIcon'
import { useGameIcons } from '../lib/gameIcons'

/** Nav entry -> the CS2 icon key (ui/icons.py UI_ICON_KEYS). */
const CS2: Record<string, string> = {
  dashboard: 'season_stats',
  matches: 'recent',
  aim: 'crosshair_circle',
  duels: 'vs_mask',
  utility: 'hegrenade',
  impact: 'flair0',
  maps: 'voteloadbackup',
  progress: 'xp_rank',
  settings: 'settings',
}

export function NavIcon({ name }: { name: string }) {
  const icons = useGameIcons().data
  const game = icons?.[CS2[name] ?? '']
  if (!game) return null
  return <GameIcon icon={game} size={18} square />
}

export function BrandMark() {
  const icons = useGameIcons().data
  const logo = icons?.cs2_logo_stacked
  if (logo) return <img className="brand-logo" src={logo[0]} alt="" />
  return (
    <svg className="brand-mark" viewBox="0 0 28 28" width="28" height="28" aria-hidden="true">
      <rect width="28" height="28" rx="7" fill="var(--primary)" />
      <g fill="none" stroke="var(--text-inverse)" strokeWidth="2.2" strokeLinecap="round">
        <circle cx="14" cy="14" r="6" />
        <path d="M14 4.5v4M14 19.5v4M4.5 14h4M19.5 14h4" />
      </g>
    </svg>
  )
}
