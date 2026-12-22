import { fmtRatio } from '../../lib/fmt'
import { type Translate } from '../../lib/i18n'
import { DataTable } from '../../components/DataTable'
import { Meters, Panel, StatTiles, tier, type MeterItem } from '../../components/viz'
import { type MatchBundle } from './model'

const HITGROUPS = ['head', 'neck', 'chest', 'stomach', 'left_arm', 'right_arm', 'left_leg', 'right_leg', 'other']

export function Shooting({ data, t }: { data: MatchBundle['tabs']['shooting']; t: Translate }) {
  // [label, value, unit, good, bad, lower is better]
  const metrics: Array<[string, string, number | null, string, number, number, boolean?]> = [
    ['acc', t('m_acc', 'Accuracy'), data.accuracy_pct, '%', 22, 14],
    ['fa', t('m_first_acc', 'First-shot accuracy'), data.first_shot_accuracy_pct, '%', 25, 15],
    ['hs', t('m_hs', 'Head hits'), data.headshot_hit_pct, '%', 25, 12],
    ['cs', t('m_cs', 'Counter-strafe'), data.counter_strafe_pct, '%', 80, 60],
    ['mv', t('m_moving', 'Moving shots'), data.moving_shot_pct, '%', 15, 30, true],
    ['rk', t('m_risky', 'Risky shots'), data.risky_shot_pct, '%', 10, 25, true],
    ['err', t('m_err', 'Median aim error'), data.median_aim_error, '°', 2, 4, true],
    ['dur', t('m_dur', 'Median duel duration'), data.median_duel_duration, ' s', 0.6, 1.2, true],
  ]
  const total = Object.values(data.hitgroups).reduce((sum, n) => sum + n, 0)
  const hits: MeterItem[] = HITGROUPS.filter((group) => data.hitgroups[group]).map((group) => ({
    key: group,
    label: t(`hg_${group}`, group.replace('_', ' ')),
    value: data.hitgroups[group],
    text: String(data.hitgroups[group]),
    sub: `${total ? Math.round((data.hitgroups[group] / total) * 100) : 0}% · ${Math.round(data.damage_by_hitgroup[group] ?? 0)} ${t('damage', 'Damage')}`,
    tone: group === 'head' ? 'accent' : 'normal',
  }))
  return (
    <>
      <StatTiles
        columns={4}
        items={metrics.map(([key, label, value, unit, good, bad, low]) => ({
          key,
          label,
          value: value == null ? '—' : `${fmtRatio(value, 1)}${unit}`,
          tone: tier(value, good, bad, low),
        }))}
      />
      <div className="panel-grid">
        <Panel title={t('hit_placement', 'Hit placement')} aside={`${data.hits} ${t('col_hits', 'hits')} / ${data.shots} ${t('col_shots', 'shots')}`}>
          <Meters items={hits} empty={t('no_data', 'No data for the selected filters.')} />
        </Panel>
        <Panel title={t('shots_summary', 'Shot summary')}>
          <StatTiles
            columns={2}
            items={[
              { key: 'shots', label: t('col_shots', 'Shots'), value: String(data.shots) },
              {
                key: 'hits',
                label: t('col_hits', 'Hits'),
                value: String(data.hits),
                sub: data.shots ? `${fmtRatio((data.hits / data.shots) * 100, 1)}%` : undefined,
              },
              {
                key: 'head',
                label: t('hg_head', 'Head'),
                value: String(data.hitgroups.head ?? 0),
                sub: total ? `${fmtRatio(((data.hitgroups.head ?? 0) / total) * 100, 1)}%` : undefined,
                tone: 'accent',
              },
              {
                key: 'dmg',
                label: t('damage', 'Damage'),
                value: String(Math.round(Object.values(data.damage_by_hitgroup).reduce((sum, n) => sum + n, 0))),
              },
            ]}
          />
        </Panel>
      </div>
      <section className="content-section">
        <div className="section-heading">
          <h2>{t('weapons', 'Weapons')}</h2>
        </div>
        {data.table ? (
          <DataTable payload={data.table} settingsKey="match-weapons" />
        ) : (
          <div className="empty-state">{t('no_data', 'No data for the selected filters.')}</div>
        )}
      </section>
    </>
  )
}
