import { useTranslations } from '../lib/i18n'

export function FaceitBadge({ level, icons }: { level: number; icons?: Record<number, string> }) {
  const { t } = useTranslations()
  const icon = icons?.[level]
  return (
    <span className="faceit-cell" title={level === 0 ? t('faceit_unranked', 'Unranked') : `FACEIT level ${level}`}>
      {icon ? <img src={icon} alt="" /> : '—'}
    </span>
  )
}
