import { Link } from 'react-router-dom'
import { ProgressBar } from '../../components/ProgressBar'
import { Panel, Ring } from '../../components/viz'
import { MapCell } from '../../components/MapCell'
import { prettyMap } from '../../lib/cells'
import { type Translate } from '../../lib/i18n'
import { Icon } from '../../components/Icon'
import { useMapArtwork } from '../../lib/mapArtwork'
import { isNumber } from '../../lib/stats'
import { type DashboardData, type Summary } from './model'
import { useFilterParams } from '../../lib/params'

const RINGS = [
  ['win_rate', 'dash_win_rate', 'Win rate'],
  ['round_win', 'dash_round_win', 'Rounds won'],
  ['open_win_pct', 'opening_win_rate', 'Opening win rate'],
  ['clutch_pct', 'radar_clutch', 'Clutches'],
  ['traded_pct', 'dash_traded', 'Deaths traded'],
  ['cs_pct', 'dash_counter_strafe', 'Counter-strafe'],
] as const

/** Percentage points against the period before. */
function Change({ value }: { value: number | null | undefined }) {
  if (value == null || !Number.isFinite(value) || Math.round(value) === 0) return null
  return (
    <small className={value > 0 ? 'up' : 'down'}>
      <Icon name={value > 0 ? 'sort-up' : 'sort-down'} size={9} />
      {Math.round(Math.abs(value))}
    </small>
  )
}

export function Rings({ summary, t }: { summary: Summary; t: Translate }) {
  return (
    <Panel
      className="rings-panel"
      help={t('help_dash_success_rates', 'How often each thing works out. The arrow compares with the period before.')}
      title={t('dash_success_rates', 'Success rates')}
    >
      <div className="ring-grid">
        {RINGS.map(([id, key, fallback]) => (
          <Ring key={id} value={summary.cur[id]} label={t(key, fallback)} caption={<Change value={summary.delta?.[id]} />} />
        ))}
      </div>
    </Panel>
  )
}

export function MapList({ data, t }: { data: DashboardData; t: Translate }) {
  const { setMany } = useFilterParams()
  const rows = [...(data.by_map ?? [])].sort((a, b) => b.n - a.n).slice(0, 7)
  const { artOf } = useMapArtwork(
    rows.map((r) => r.map),
    true,
  )
  const number = (v: number | null, digits: number) => (isNumber(v) ? v.toFixed(digits) : '—')
  return (
    <Panel
      help={t('help_nav_maps', 'Every map over its own last matches. Click a map to open its page.')}
      title={t('nav_maps', 'Maps')}
      aside={data.scope?.last_n ? t('maps_per_map', 'last {n} on each map').replace('{n}', String(data.scope.last_n)) : undefined}
      actions={
        <Link to="/maps">
          {t('dash_view_all', 'All')} <Icon name="link" size={12} />
        </Link>
      }
    >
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
                <Link to="/maps" onClick={() => setMany('maps', [row.map])}>
                  <MapCell icon={artOf(row.map)?.icon} name={prettyMap(row.map)} />
                </Link>
              </td>
              <td>{row.n}</td>
              <td>
                <ProgressBar value={row.win_rate ?? 0} />
                <span className="share-value">{isNumber(row.win_rate) ? `${number(row.win_rate, 0)}%` : '—'}</span>
              </td>
              <td>{number(row.rating, 2)}</td>
              <td>{number(row.adr, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  )
}

export function WeaponList({ data, t }: { data: DashboardData; t: Translate }) {
  const rows = [...(data.by_weapon ?? [])].sort((a, b) => b.duels - a.duels).slice(0, 7)
  const total = (data.by_weapon ?? []).reduce((sum, r) => sum + r.duels, 0)
  return (
    <Panel help={t('help_dash_weapons', 'The weapons you fight with: share of duels, K/D and accuracy.')} title={t('dash_weapons', 'Weapons')}>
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
                <ProgressBar value={total ? (row.duels / total) * 100 : 0} />
                <span className="share-value">{total ? Math.round((row.duels / total) * 100) : 0}%</span>
              </td>
              <td>{isNumber(row.kd) ? row.kd.toFixed(2) : '—'}</td>
              <td>{isNumber(row.accuracy) ? `${row.accuracy.toFixed(1)}%` : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  )
}
