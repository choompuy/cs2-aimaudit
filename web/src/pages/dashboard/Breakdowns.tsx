import { Link } from 'react-router-dom'
import { MapCell } from '../../components/MapCell'
import { prettyMap } from '../../lib/cells'
import { type Translate } from '../../lib/i18n'
import { useMapArtwork } from '../../lib/mapArtwork'
import { isNumber } from '../../lib/stats'
import { type DashboardData, type Summary } from './model'

const RINGS = [
  ['win_rate', 'dash_win_rate', 'Win rate'],
  ['round_win', 'dash_round_win', 'Rounds won'],
  ['open_win_pct', 'opening_win_rate', 'Opening win rate'],
  ['clutch_pct', 'radar_clutch', 'Clutches'],
  ['traded_pct', 'dash_traded', 'Deaths traded'],
  ['cs_pct', 'dash_counter_strafe', 'Counter-strafe'],
] as const

export function Rings({ summary, t }: { summary: Summary; t: Translate }) {
  return (
    <section className="panel rings-panel">
      <h2>{t('dash_success_rates', 'Success rates')}</h2>
      <div className="ring-grid">
        {RINGS.map(([id, key, fallback]) => {
          const value = summary.cur[id]
          const share = isNumber(value) ? Math.max(0, Math.min(100, value)) : 0
          return (
            <figure key={id}>
              <svg viewBox="0 0 36 36" role="img" aria-label={`${t(key, fallback)}: ${isNumber(value) ? Math.round(value) : '—'}%`}>
                <circle cx="18" cy="18" r="15.5" pathLength="100" />
                <circle cx="18" cy="18" r="15.5" pathLength="100" className="ring-value" strokeDasharray={`${share} 100`} />
                <text x="18" y="18" dominantBaseline="central">
                  {isNumber(value) ? `${Math.round(value)}%` : '—'}
                </text>
              </svg>
              <figcaption>{t(key, fallback)}</figcaption>
            </figure>
          )
        })}
      </div>
    </section>
  )
}

export function MapList({ data, search, t }: { data: DashboardData; search: string; t: Translate }) {
  const rows = [...(data.by_map ?? [])].sort((a, b) => b.n - a.n).slice(0, 7)
  const { artOf } = useMapArtwork(
    rows.map((r) => r.map),
    false,
    true,
  )
  const number = (v: number | null, digits: number) => (isNumber(v) ? v.toFixed(digits) : '—')
  return (
    <section className="panel">
      <header>
        <h2>{t('nav_maps', 'Maps')}</h2>
        <Link to={`/maps${search}`}>{t('dash_view_all', 'All')} →</Link>
      </header>
      <table className="mini-table">
        <thead>
          <tr>
            <th>{t('col_map', 'Map')}</th>
            <th>{t('matches', 'matches')}</th>
            <th>{t('dash_win_rate', 'Win rate')}</th>
            <th>{t('dash_rating', 'Rating')}</th>
            <th>{t('col_adr', 'ADR')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.map}>
              <td>
                <MapCell icon={artOf(row.map)?.icon} name={prettyMap(row.map)} />
              </td>
              <td>{row.n}</td>
              <td>
                <span className="share-bar" aria-hidden="true">
                  <i style={{ width: `${row.win_rate ?? 0}%` }} />
                </span>
                <span className="share-value">{isNumber(row.win_rate) ? `${number(row.win_rate, 0)}%` : '—'}</span>
              </td>
              <td>{number(row.rating, 2)}</td>
              <td>{number(row.adr, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

export function WeaponList({ data, t }: { data: DashboardData; t: Translate }) {
  const rows = [...(data.by_weapon ?? [])].sort((a, b) => b.duels - a.duels).slice(0, 7)
  const total = (data.by_weapon ?? []).reduce((sum, r) => sum + r.duels, 0)
  return (
    <section className="panel">
      <h2>{t('dash_weapons', 'Weapons')}</h2>
      <table className="mini-table">
        <thead>
          <tr>
            <th>{t('col_weapon', 'Weapon')}</th>
            <th>{t('dash_duel_share', 'Share of duels')}</th>
            <th>{t('m_kd', 'K/D')}</th>
            <th>{t('col_accuracy', 'Accuracy')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.weapon}>
              <td>
                {data.weapon_icons?.[row.weapon] ? (
                  <img className="weapon-art" src={data.weapon_icons[row.weapon]} alt={row.weapon} title={row.weapon} />
                ) : (
                  row.weapon
                )}
              </td>
              <td>
                <span className="share-bar" aria-hidden="true">
                  <i style={{ width: `${total ? (row.duels / total) * 100 : 0}%` }} />
                </span>
                <span className="share-value">{total ? Math.round((row.duels / total) * 100) : 0}%</span>
              </td>
              <td>{isNumber(row.kd) ? row.kd.toFixed(2) : '—'}</td>
              <td>{isNumber(row.accuracy) ? `${row.accuracy.toFixed(1)}%` : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
