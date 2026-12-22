import { useState } from 'react'
import { BODY } from './hitBody'
import { enumLabel } from '../lib/cells'
import { fmtPct } from '../lib/fmt'
import type { Translate } from '../lib/i18n'

interface HitRegion {
  zone: string
  hits: number
  damage: number
  share: number
}

interface Props {
  groups: HitRegion[]
  t: Translate
}

const BODY_ZONES = ['head', 'neck', 'chest', 'stomach', 'right_arm', 'left_arm', 'right_leg', 'left_leg']

export function HitDistribution({ groups, t }: Props) {
  const [activeZone, setActiveZone] = useState<string | null>(null)
  const byZone = new Map(groups.map((region) => [region.zone, region]))
  const regions = BODY_ZONES.map((zone) => byZone.get(zone) ?? { zone, hits: 0, damage: 0, share: 0 })
  for (const region of groups) if (!BODY_ZONES.includes(region.zone)) regions.push(region)
  const totalHits = groups.reduce((sum, region) => sum + region.hits, 0)
  const totalDamage = groups.reduce((sum, region) => sum + region.damage, 0)
  const maxHits = Math.max(1, ...groups.map((region) => region.hits))
  const headShare = byZone.get('head')?.share ?? 0
  const fill = (hits: number) =>
    hits ? `color-mix(in srgb, var(--accent) ${Math.round(22 + (78 * hits) / maxHits)}%, var(--surface-3))` : 'var(--surface-3)'

  return (
    <div className="hit-distribution">
      <p className="aim-panel-note">
        {t(
          'aim_hit_explainer',
          'Each body region is shaded by its share of all hits. Hover a region or its row to compare hit count, damage and share.',
        )}
      </p>
      <div className="hitdist-stats">
        <div>
          <strong>{totalHits.toLocaleString()}</strong>
          <span>{t('col_hits', 'Hits')}</span>
        </div>
        <div>
          <strong>{totalDamage.toLocaleString()}</strong>
          <span>{t('hit_dmg', 'Damage')}</span>
        </div>
        <div>
          <strong>{fmtPct(headShare, 1)}</strong>
          <span>{t('aim_head_share', 'Head share of hits')}</span>
        </div>
      </div>
      <div className="hitdist-content">
        <BodyFigure byZone={byZone} fill={fill} activeZone={activeZone} onHover={setActiveZone} t={t} />
        <RegionTable regions={regions} fill={fill} activeZone={activeZone} onHover={setActiveZone} t={t} />
      </div>
    </div>
  )
}

interface HoverProps {
  fill: (hits: number) => string
  activeZone: string | null
  onHover: (zone: string | null) => void
  t: Translate
}

function BodyFigure({ byZone, fill, activeZone, onHover, t }: HoverProps & { byZone: Map<string, HitRegion> }) {
  return (
    <svg className="hitdist-body" viewBox="16 2 128 342" role="img" aria-label={t('aim_hit_placement', 'Hit placement')}>
      {BODY.map(([zone, path]) => {
        const region = byZone.get(zone)
        return (
          <path
            key={zone}
            d={path}
            className={`hitdist-part${region?.hits ? ' hit' : ''}${activeZone === zone ? ' active' : ''}`}
            style={{ fill: fill(region?.hits ?? 0) }}
            onMouseEnter={() => onHover(zone)}
            onMouseLeave={() => onHover(null)}
          >
            <title>{`${enumLabel('zone', zone, t)} · ${region?.hits ?? 0} ${t('col_hits', 'hits').toLowerCase()} · ${region?.damage ?? 0} ${t('hit_dmg', 'damage').toLowerCase()} · ${fmtPct(region?.share ?? 0, 1)}`}</title>
          </path>
        )
      })}
    </svg>
  )
}

function RegionTable({ regions, fill, activeZone, onHover, t }: HoverProps & { regions: HitRegion[] }) {
  return (
    <div className="hitdist-table-wrap">
      <table className="hitdist-table">
        <thead>
          <tr>
            <th>{t('hit_region', 'Region')}</th>
            <th>{t('col_hits', 'Hits')}</th>
            <th>{t('hit_dmg', 'Damage')}</th>
            <th>%</th>
          </tr>
        </thead>
        <tbody>
          {regions.map((region) => (
            <tr
              key={region.zone}
              className={`${region.hits ? '' : 'zero'}${activeZone === region.zone ? ' active' : ''}`}
              onMouseEnter={() => onHover(region.zone)}
              onMouseLeave={() => onHover(null)}
            >
              <td>
                <i style={{ background: region.hits ? fill(region.hits) : 'var(--surface-3)' }} />
                {enumLabel('zone', region.zone, t)}
              </td>
              <td>{region.hits}</td>
              <td>{region.damage}</td>
              <td>{fmtPct(region.share, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
