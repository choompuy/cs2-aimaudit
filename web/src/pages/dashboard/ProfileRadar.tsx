import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from 'recharts'
import { Icon } from '../../components/Icon'
import { Panel } from '../../components/viz'
import { type Translate } from '../../lib/i18n'
import { isNumber } from '../../lib/stats'
import { type Radar as RadarValues } from './model'

const AXES = [
  ['aim', 'nav_shooting', 'Aim'],
  ['utility', 'nav_utility', 'Utility'],
  ['opening', 'radar_opening', 'Openings'],
  ['trades', 'radar_trades', 'Trades'],
  ['clutch', 'radar_clutch', 'Clutches'],
  ['movement', 'radar_movement', 'Movement'],
] as const

type ProfileRow = { label: string; value: number; before?: number }

/** Six skills, 0-100: this period filled, the previous one dashed. The list is the text version. */
export function ProfileRadar({ current, previous, t }: { current?: RadarValues; previous?: RadarValues | null; t: Translate }) {
  const rows = AXES.flatMap(([id, key, fallback]) => {
    const value = current?.[id]
    const before = previous?.[id]
    return isNumber(value) ? [{ label: t(key, fallback), value, before: isNumber(before) ? before : undefined }] : []
  })
  const hasPrevious = rows.some((row) => row.before != null)
  return (
    <Panel
      className="radar-panel"
      help={t('help_dash_scores', 'Six skills from 0 to 100. Filled is this period, dashed is the one before.')}
      title={t('dash_scores', 'Performance profile')}
    >
      {rows.length >= 3 && (
        <ResponsiveContainer width="100%" height={210}>
          <RadarChart data={rows} outerRadius="72%" aria-label={t('dash_scores', 'Performance profile')}>
            <PolarGrid stroke="var(--border-strong)" />
            <PolarAngleAxis dataKey="label" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} />
            <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
            {hasPrevious && <Radar dataKey="before" stroke="var(--chart-axis)" strokeDasharray="4 3" fill="none" isAnimationActive={false} />}
            <Radar dataKey="value" stroke="var(--accent)" fill="var(--accent)" fillOpacity={0.28} isAnimationActive={false} />
            <Tooltip
              content={({ active, payload }) => {
                const row = payload?.[0]?.payload as ProfileRow | undefined
                if (!active || !row) return null
                const change = row.before == null ? null : Math.round(row.value) - Math.round(row.before)
                return (
                  <div className="profile-tooltip">
                    <strong>{row.label}</strong>
                    <span>
                      {t('dash_profile_previous', 'Previous period')} <b>{row.before == null ? '—' : Math.round(row.before)}</b>
                    </span>
                    <span style={{ color: 'var(--text-primary)' }}>
                      {t('dash_profile_current', 'Current period')} <b>{Math.round(row.value)}</b>
                    </span>
                    {change != null && (
                      <span>
                        {t('dash_profile_change', 'Change')}{' '}
                        <b className={change > 0 ? 'up' : change < 0 ? 'down' : ''}>
                          {change > 0 ? '+' : ''}
                          {change}
                        </b>
                      </span>
                    )}
                  </div>
                )
              }}
            />
          </RadarChart>
        </ResponsiveContainer>
      )}
      <div className="profile-legend">
        <span>
          <i className="profile-current" />
          {t('dash_profile_current', 'Current period')}
        </span>
        {hasPrevious && (
          <span>
            <i className="profile-previous" />
            {t('dash_profile_previous', 'Previous period')}
          </span>
        )}
      </div>
      <ul className="radar-values">
        {rows.map((row) => {
          const change = row.before == null ? null : Math.round(row.value - row.before)
          return (
            <li key={row.label}>
              <span>{row.label}</span>
              <b>{Math.round(row.value)}</b>
              <small className={change ? (change > 0 ? 'up' : 'down') : ''}>
                {change == null ? (
                  ''
                ) : change > 0 ? (
                  <>
                    <Icon name="sort-up" size={9} />
                    {change}
                  </>
                ) : change < 0 ? (
                  <>
                    <Icon name="sort-down" size={9} />
                    {-change}
                  </>
                ) : (
                  '='
                )}
              </small>
            </li>
          )
        })}
      </ul>
    </Panel>
  )
}
