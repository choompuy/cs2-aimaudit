import { DataTable } from '../../components/DataTable'
import { HitDistribution } from '../../components/HitDistribution'
import { Panel, Split, StatTiles } from '../../components/viz'
import { fmtRatio } from '../../lib/fmt'
import { type Translate } from '../../lib/i18n'
import { type TablePayload } from '../../components/DataTable'
import { type MatchBundle } from './model'

/** Body zones for the silhouette, from the hit and damage counts per hit group. */
function regions(hits: Record<string, number>, damage: Record<string, number>) {
  const total = Object.values(hits).reduce((sum, n) => sum + n, 0)
  return Object.entries(hits)
    .map(([zone, n]) => ({ zone, hits: n, damage: Math.round(damage[zone] ?? 0), share: total ? (n / total) * 100 : 0 }))
    .sort((a, b) => b.hits - a.hits)
}

/** Shots per weapon, for the split bar. */
function weaponShots(table: TablePayload | null) {
  if (!table) return []
  const weapon = table.cols.findIndex((c) => c.k === 'weapon')
  const shots = table.cols.findIndex((c) => c.k === 'shots')
  return table.rows.map((row) => ({ key: row.k, label: String(row.c[weapon]?.[1] ?? row.k), value: Number(row.c[shots]?.[0] ?? 0) }))
}

export function Shooting({ data, t }: { data: MatchBundle['tabs']['shooting']; t: Translate }) {
  const empty = t('no_data', 'No data for the selected filters.')
  const percent = (value: number | null) => (value == null ? '—' : `${fmtRatio(value, 1)}%`)
  return (
    <>
      <div className="panel-grid">
        <Panel title={t('hit_placement', 'Hit placement')} aside={`${data.hits} ${t('col_hits', 'hits')} / ${data.shots} ${t('col_shots', 'shots')}`}>
          <HitDistribution groups={regions(data.hitgroups, data.damage_by_hitgroup)} t={t} />
        </Panel>
        <div className="match-stack">
          <Panel title={t('shots_summary', 'Shot summary')}>
            <StatTiles
              columns={3}
              items={[
                { key: 'shots', label: t('col_shots', 'Shots'), value: String(data.shots) },
                { key: 'hits', label: t('col_hits', 'Hits'), value: String(data.hits) },
                {
                  key: 'dmg',
                  label: t('damage', 'Damage'),
                  value: String(Math.round(Object.values(data.damage_by_hitgroup).reduce((sum, n) => sum + n, 0))),
                },
                { key: 'hs', label: t('m_hs', 'Head hits'), value: percent(data.headshot_hit_pct) },
                { key: 'cs', label: t('m_cs', 'Counter-strafe'), value: percent(data.counter_strafe_pct) },
                {
                  key: 'dur',
                  label: t('m_dur', 'Median duel duration'),
                  value: data.median_duel_duration == null ? '—' : `${fmtRatio(data.median_duel_duration, 1)} s`,
                },
              ]}
            />
          </Panel>
          <Panel title={t('match_shots_by_weapon', 'Shots by weapon')}>
            <Split items={weaponShots(data.table)} empty={empty} />
          </Panel>
        </div>
      </div>
      <section className="content-section">
        <div className="section-heading">
          <h2>{t('weapons', 'Weapons')}</h2>
        </div>
        {data.table ? <DataTable payload={data.table} settingsKey="match-weapons" /> : <div className="empty-state">{empty}</div>}
      </section>
    </>
  )
}
