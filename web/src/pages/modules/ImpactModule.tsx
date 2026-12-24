import { fmtPct, fmtRatio } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { ScoreBreakdown } from '../../components/ScoreBreakdown'
import { Meters, Mirror, Panel, StatTiles } from '../../components/viz'
import { type DataRow, Funnel, obj, rows, num } from './shared'

export function ImpactModule({ data }: { data: DataRow }) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const scores = obj(data.scores)
  const impactParts = rows(scores.impact_parts).map((part) => ({ part: String(part.part), value: num(part.value), weight: num(part.weight) ?? 0 }))
  return (
    <>
      <ScoreBreakdown
        title={t('dc_score_impact', 'Impact score')}
        score={num(scores.impact)}
        parts={impactParts.filter((part): part is { part: string; value: number; weight: number } => part.value != null && part.weight > 0)}
        t={t}
        emptyLabel={empty}
      />
      <KastAndFunnel kast={obj(data.kast)} funnel={data.funnel} empty={empty} t={t} />
      <IsolationPanel iso={obj(data.iso)} t={t} />
      <TimingAndRole timing={obj(data.timing)} role={typeof data.role === 'string' ? data.role : null} empty={empty} t={t} />
    </>
  )
}

type ImpactProps = { t: Translate }

function KastAndFunnel({ kast, funnel, empty, t }: ImpactProps & { kast: DataRow; funnel: unknown; empty: string }) {
  const rounds = num(kast.rounds) ?? 0
  return (
    <div className="panel-grid">
      <Panel className="span-3" title={t('impact_kast', 'KAST components')} aside={`${rounds} ${t('dc_rounds_n', 'rounds')}`}>
        <Meters
          empty={empty}
          max={rounds || 1}
          items={(['k', 'a', 's', 't'] as const).map((key) => ({
            key,
            label: t(`dc_kast_${key}`, key.toUpperCase()),
            value: num(kast[key]),
            text: String(kast[key] ?? 0),
            sub: rounds ? fmtPct(((num(kast[key]) ?? 0) / rounds) * 100, 0) : undefined,
            tone: 'accent' as const,
          }))}
        />
      </Panel>
      <Panel className="span-3" title={t('dc_trade_funnel', 'Trade funnel')}>
        <Funnel value={funnel} t={t} />
      </Panel>
    </div>
  )
}

// how far from a teammate I die, and what that costs
function IsolationPanel({ iso, t }: ImpactProps & { iso: DataRow }) {
  return (
    <Panel className="span-6 impact-isolation" title={t('dc_isolation', 'Isolation at death')} aside={`n=${iso.n ?? 0}`}>
      <StatTiles
        items={[
          {
            key: 'med',
            label: t('median_distance', 'Median distance to a teammate'),
            value: `${fmtRatio(num(iso.med), 0)} u`,
            sub: `~${fmtRatio((num(iso.med) ?? 0) / 52.5, 0)} m`,
          },
          {
            key: 'zone',
            label: t('dc_fn_in_zone', 'In trade zone'),
            value: fmtPct(num(iso.in_zone_pct), 0),
            sub: `${iso.in_zone ?? 0}/${iso.n ?? 0}`,
          },
          {
            key: 'tz',
            label: `${t('dc_fn_avenged', 'Avenged')} · ${t('dc_fn_in_zone', 'In trade zone').toLowerCase()}`,
            value: fmtPct(num(iso.traded_in_zone), 0),
            tone: 'positive',
          },
          { key: 'ta', label: `${t('dc_fn_avenged', 'Avenged')} · solo`, value: fmtPct(num(iso.traded_alone), 0), tone: 'negative' },
          { key: 'near', label: `${t('opening_win_rate', 'Opening win rate')} · near`, value: fmtPct(num(iso.open_wr_near), 0) },
          { key: 'far', label: `${t('opening_win_rate', 'Opening win rate')} · solo`, value: fmtPct(num(iso.open_wr_far), 0) },
        ]}
      />
    </Panel>
  )
}

function TimingAndRole({ timing, role, empty, t }: ImpactProps & { timing: DataRow; role: string | null; empty: string }) {
  const bins = Array.isArray(timing.bins) ? (timing.bins as number[]) : []
  return (
    <div className="panel-grid">
      <Panel
        className="span-8"
        title={t('dc_timing', 'When I kill and die')}
        aside={t('dc_after_bomb', 'Deaths after the bomb plant: {v:.0f}% (n={n}).')
          .replace('{v:.0f}', fmtRatio(num(timing.after_bomb_pct), 0))
          .replace('{n}', String(timing.deaths_n ?? 0))}
      >
        {bins.length > 1 ? (
          <Mirror
            up={(timing.kills as number[]) ?? []}
            down={(timing.deaths as number[]) ?? []}
            labels={bins.slice(0, -1).map((b) => `${b}s`)}
            upName={t('col_kills', 'Kills')}
            downName={t('col_deaths', 'Deaths')}
          />
        ) : (
          <div className="panel-empty">{empty}</div>
        )}
      </Panel>
      {role && (
        <Panel className="span-4" title={t('dc_role', 'Role (auto)')}>
          <div className="role-card">
            <strong>{t(`dc_role_${role}`, role)}</strong>
            <p>{t(`dc_role_${role}_why`, '')}</p>
          </div>
        </Panel>
      )}
    </div>
  )
}
