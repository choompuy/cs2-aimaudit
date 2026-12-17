import { useState } from 'react'
import { enumLabel } from '../lib/cells'
import { fmtPct } from '../lib/fmt'
import type { Translate } from '../lib/i18n'

export interface HitRegion {
  zone: string
  hits: number
  damage: number
  share: number
}

interface Props {
  groups: HitRegion[]
  t: Translate
}

const BODY: readonly [string, string][] = [
  [
    'right_leg',
    'M49 184 Q64 192 76 198 Q80 201 79 210 L78 250 Q77 258 77 266 Q79 284 75 302 L73 322 Q75 330 78 335 Q79 340 74 340 L57 340 Q51 340 53 335 Q57 329 59 322 L57 302 Q52 284 54 266 Q55 258 55 250 L51 214 Q48 198 49 184 Z',
  ],
  [
    'left_leg',
    'M111 184 Q96 192 84 198 Q80 201 81 210 L82 250 Q83 258 83 266 Q81 284 85 302 L87 322 Q85 330 82 335 Q81 340 86 340 L103 340 Q109 340 107 335 Q103 329 101 322 L103 302 Q108 284 106 266 Q105 258 105 250 L109 214 Q112 198 111 184 Z',
  ],
  ['stomach', 'M54 137 L106 137 Q105 150 107 160 Q111 172 111 182 Q100 189 88 195 Q80 199 72 195 Q60 189 49 182 Q49 172 53 160 Q55 150 54 137 Z'],
  [
    'chest',
    'M68 56 Q80 60 92 56 Q106 58 113 63 Q119 67 118 76 Q117 94 113 108 Q110 122 108 134 L52 134 Q50 122 47 108 Q43 94 42 76 Q41 67 47 63 Q54 58 68 56 Z',
  ],
  [
    'right_arm',
    'M42 60 Q28 60 25 74 Q22 86 22 100 L22 130 Q20 146 20 160 L20 178 Q17 188 19 197 Q22 205 28 204 Q35 202 35 194 L35 180 Q37 164 38 148 L39 132 Q40 116 40 100 L41 84 Q42 72 47 65 Z',
  ],
  [
    'left_arm',
    'M118 60 Q132 60 135 74 Q138 86 138 100 L138 130 Q140 146 140 160 L140 178 Q143 188 141 197 Q138 205 132 204 Q125 202 125 194 L125 180 Q123 164 122 148 L121 132 Q120 116 120 100 L119 84 Q118 72 113 65 Z',
  ],
  ['neck', 'M69 47 Q80 57 91 47 L91 57 Q89 64 80 68 Q71 64 69 57 Z'],
  ['head', 'M80 4 C92 4 99 14 99 27 C99 41 91 52 80 52 C69 52 61 41 61 27 C61 14 68 4 80 4 Z'],
]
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
        <svg className="hitdist-body" viewBox="16 2 128 342" role="img" aria-label={t('aim_hit_placement', 'Hit placement by body region')}>
          {BODY.map(([zone, path]) => {
            const region = byZone.get(zone)
            return (
              <path
                key={zone}
                d={path}
                className={`hitdist-part${region?.hits ? ' hit' : ''}${activeZone === zone ? ' active' : ''}`}
                style={{ fill: fill(region?.hits ?? 0) }}
                onMouseEnter={() => setActiveZone(zone)}
                onMouseLeave={() => setActiveZone(null)}
              >
                <title>{`${enumLabel('zone', zone, t)} · ${region?.hits ?? 0} ${t('col_hits', 'hits').toLowerCase()} · ${region?.damage ?? 0} ${t('hit_dmg', 'damage').toLowerCase()} · ${fmtPct(region?.share ?? 0, 1)}`}</title>
              </path>
            )
          })}
        </svg>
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
                  onMouseEnter={() => setActiveZone(region.zone)}
                  onMouseLeave={() => setActiveZone(null)}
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
      </div>
    </div>
  )
}
