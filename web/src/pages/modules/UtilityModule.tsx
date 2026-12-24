import { type CSSProperties } from 'react'
import { fmtMoney, fmtPct, fmtRatio, fmtSeconds } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { RowsTable } from '../../components/RowsTable'
import { ScoreBreakdown } from '../../components/ScoreBreakdown'
import { Meters, Panel, StatTiles, tier } from '../../components/viz'
import { type DataRow, SectionTitle, obj, rows, num } from './shared'

const NADES: Array<[string, string, string]> = [
  ['flash', 'ut_kind_flash', 'Flashes'],
  ['smoke', 'ut_kind_smoke', 'Smokes'],
  ['he', 'ut_kind_he', 'HE'],
  ['molotov', 'ut_kind_molotov', 'Molotovs'],
  ['decoy', 'ut_kind_decoy', 'Decoys'],
]

export function UtilityModule({ data, icons }: { data: DataRow; icons?: Record<string, string> }) {
  const { t } = useTranslations()
  const util = obj(data.util)
  const thrown = num(util.thrown) ?? 0
  if (!thrown) return <div className="empty-state">{t('dc_util_none', 'The match caches carry no utility data.')}</div>
  return (
    <>
      <UtilityScore scores={obj(data.scores)} t={t} />
      <UtilityTiles util={util} scores={obj(data.scores)} thrown={thrown} icons={icons} t={t} />
      <ThrowShare util={util} thrown={thrown} t={t} />
      <UtilityHistory util={util} t={t} />
    </>
  )
}

type UtilityProps = { util: DataRow; t: Translate }

function UtilityScore({ scores, t }: { scores: DataRow; t: Translate }) {
  const empty = t('no_data', 'No data for the selected filters.')
  return (
    <ScoreBreakdown
      title={t('dc_score_utility', 'Utility score')}
      score={num(scores.utility)}
      parts={[
        ...rows(scores.utility_parts).map((part) => ({
          part: String(part.part),
          value: num(part.value),
          weight:
            (num(part.weight) ?? 0) *
            (num(scores.utility_quality) != null && num(scores.utility_quantity) != null ? 0.6 : num(scores.utility_quality) != null ? 1 : 0),
        })),
        ...(num(scores.utility_quantity) != null
          ? [{ part: 'quantity', value: num(scores.utility_quantity)!, weight: num(scores.utility_quality) != null ? 0.4 : 1 }]
          : []),
      ].filter((part): part is { part: string; value: number; weight: number } => part.value != null && part.weight > 0)}
      t={t}
      emptyLabel={empty}
    />
  )
}

function UtilityTiles({ util, scores, thrown, icons, t }: UtilityProps & { scores: DataRow; thrown: number; icons?: Record<string, string> }) {
  return (
    <StatTiles
      columns={4}
      items={[
        {
          key: 'thrown',
          label: t('dc_nade_count', 'How many grenades thrown'),
          value: String(thrown),
          sub: `${fmtRatio(num(util.per_round), 2)} ${t('dc_per_round', 'grenades per round')}`,
        },
        {
          key: 'ef',
          label: t('enemies_flashed', 'Enemies flashed'),
          value: String(util.enemies_flashed ?? '—'),
          sub: `${fmtRatio(num(util.per_flash), 2)} ${t('dc_part_per_flash', 'Enemies per flash').toLowerCase()}`,
          tone: tier(num(util.per_flash), 0.8, 0.4),
        },
        {
          key: 'blind',
          label: t('dc_part_per_enemy', 'Blind seconds per enemy'),
          value: fmtSeconds(num(util.per_enemy), 2),
          sub: `${fmtRatio(num(util.enemy_blind_s), 0)} s`,
        },
        { key: 'fa', label: t('dc_assist_share', 'Flash -> kill'), value: String(util.flash_assists ?? 0), sub: fmtPct(num(util.assist_share), 1) },
        {
          key: 'dmg',
          label: t('dc_util_damage', 'Grenade damage'),
          value: String(util.util_dmg ?? 0),
          sub: (
            <>
              HE {util.he_dmg ?? 0} ·{' '}
              {icons?.burning && <i className="mask-ico small" style={{ '--ico': `url("${icons.burning}")` } as CSSProperties} aria-hidden="true" />}{' '}
              {util.fire_dmg ?? 0}
            </>
          ),
        },
        {
          key: 'team',
          label: t('dc_part_team_flashed', 'Teammates blinded'),
          value: String(util.team_flashed ?? 0),
          sub: `${fmtRatio(num(util.team_blind_s), 0)} s`,
          tone: (num(util.team_flashed) ?? 0) > (num(util.enemies_flashed) ?? 0) ? 'negative' : null,
        },
        {
          key: 'unused',
          label: t('dc_unused_per_death', '$ utility per death'),
          value: fmtMoney(num(util.unused_per_death)),
          sub: `${util.deaths_held ?? 0} ${t('dc_deaths_n', 'deaths')}`,
          tone: tier(num(util.unused_per_death), 150, 300, true),
        },
        {
          key: 'q',
          label: t('dc_util_quality', 'Utility: quality'),
          value: fmtRatio(num(scores.utility_quality), 0),
          sub: `${t('dc_util_quantity', 'Utility: quantity')}: ${fmtRatio(num(scores.utility_quantity), 0)}`,
        },
      ]}
    />
  )
}

function ThrowShare({ util, thrown, t }: UtilityProps & { thrown: number }) {
  const empty = t('no_data', 'No data for the selected filters.')
  return (
    <div className="panel-grid">
      <Panel className="span-4 utility-throws" title={t('dc_share_of_throws', 'share of throws')} aside={`${thrown} ${t('dc_thrown_n', 'thrown')}`}>
        <Meters
          empty={empty}
          items={NADES.filter(([key]) => (num(util[key]) ?? 0) > 0).map(([key, label, fallback]) => ({
            key,
            label: t(label, fallback),
            value: num(util[key]),
            text: String(util[key]),
            sub: fmtPct(((num(util[key]) ?? 0) / thrown) * 100, 0),
            tone: 'normal',
          }))}
        />
      </Panel>
    </div>
  )
}

function UtilityHistory({ util, t }: UtilityProps) {
  return (
    <section className="content-section">
      <SectionTitle title={t('progress_match_history', 'Match history')} />
      <RowsTable
        settingsKey="dashboard-utility-history"
        rows={rows(util.matches)}
        columns={[
          ['date', t('date', 'Date')],
          ['map', t('col_mmap', 'Map')],
          ['per_round', t('dc_per_round', 'grenades per round')],
          ['per_flash', t('dc_part_per_flash', 'Enemies per flash')],
          ['enemy_blind_s', t('dc_part_per_enemy', 'Blind seconds per enemy')],
          ['team_flashed', t('dc_part_team_flashed', 'Teammates blinded')],
          ['unused_per_death', t('dc_unused_per_death', '$ utility per death')],
        ]}
      />
    </section>
  )
}
