import { fmtPct } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { Timing } from './ImpactCharts'
import { type DataRow, obj, rows, num } from './shared'

const pct = (value: number | null) => (value == null ? '—' : fmtPct(value, 0))

type Verdict = { title: string; pair?: [value: number, label: string][] }

/** The one thing worth changing: the widest gap between playing with and without a teammate. */
function verdictOf(iso: DataRow, t: Translate): Verdict | null {
  const near = num(iso.open_wr_near)
  const far = num(iso.open_wr_far)
  if (near != null && far != null && Math.abs(far - near) >= 5) {
    return {
      title:
        far > near
          ? t('impact_say_alone', 'You win more opening duels alone than with a teammate near.')
          : t('impact_say_near', 'You win more opening duels with a teammate near than alone.'),
      pair: [
        [far, t('duo_alone', 'Alone')],
        [near, t('duo_near', 'Teammate near')],
      ],
    }
  }
  const zone = num(iso.in_zone_pct)
  if (zone == null) return null
  return {
    title: t('impact_say_zone', 'Only {v} of your deaths happen where a teammate can trade you.').replace('{v}', pct(zone)),
  }
}

export function ImpactModule({ data }: { data: DataRow }) {
  const { t } = useTranslations()
  const scores = obj(data.scores)
  const iso = obj(data.iso)
  const kast = obj(data.kast)
  const funnel = obj(data.funnel)
  const timing = obj(data.timing)
  const role = typeof data.role === 'string' ? data.role : null
  const verdict = verdictOf(iso, t)

  const deaths = num(funnel.base) ?? 0
  const inZone = num(funnel.in_zone) ?? 0
  const avenged = num(funnel.avenged) ?? 0
  const groups = [
    { key: 'avenged', count: avenged, label: t('impact_sq_avenged', 'avenged') },
    { key: 'zone', count: Math.max(0, inZone - avenged), label: t('impact_sq_zone', 'teammate near, not avenged') },
    { key: 'alone', count: Math.max(0, deaths - Math.max(inZone, avenged)), label: t('impact_sq_alone', 'died alone') },
  ]

  const rounds = num(kast.rounds) ?? 0
  const shares = (['k', 'a', 's', 't'] as const)
    .map((key) => ({ key, value: rounds ? ((num(kast[key]) ?? 0) / rounds) * 100 : null }))
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0))

  const bins = Array.isArray(timing.bins) ? (timing.bins as number[]) : []
  const parts = rows(scores.impact_parts).filter((part) => num(part.value) != null && (num(part.weight) ?? 0) > 0)

  return (
    <div className="impact">
      {verdict && (
        <section className="impact-block impact-verdict">
          <h2>{t('impact_to_change', 'What to change')}</h2>
          <p>{verdict.title}</p>
          {verdict.pair && (
            <dl>
              {verdict.pair.map(([value, label]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{pct(value)}</dd>
                </div>
              ))}
            </dl>
          )}
        </section>
      )}

      <section className="impact-block impact-score">
        <h2>{t('dc_score_impact', 'Impact score')}</h2>
        <strong>{num(scores.impact) == null ? '—' : Math.round(num(scores.impact) ?? 0)}</strong>
        <ul>
          {parts.map((part) => (
            <li key={String(part.part)}>
              <span>{t(`dc_part_${part.part}`, String(part.part))}</span>
              <b>{Math.round(num(part.value) ?? 0)}</b>
            </li>
          ))}
        </ul>
        {role && (
          <p>
            <b>{t(`dc_role_${role}`, role)}.</b> {t(`dc_role_${role}_why`, '')}
          </p>
        )}
      </section>

      {deaths > 0 && (
        <section className="impact-block impact-deaths">
          <h2>
            {deaths} {t('impact_deaths_title', 'deaths, one square each')}
          </h2>
          <div aria-hidden="true">
            {groups.flatMap((group) => Array.from({ length: group.count }, (_, i) => <i key={`${group.key}${i}`} className={group.key} />))}
          </div>
          <ul>
            {groups.map((group) => (
              <li key={group.key} className={group.key}>
                <b>{group.count}</b> {group.label}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="impact-block impact-kast">
        <h2>
          KAST · {rounds} {t('dc_rounds_n', 'rounds')}
        </h2>
        {shares.map(({ key, value }, i) => (
          <div key={key} className={`rank-${i}`}>
            <span>{t(`dc_kast_${key}`, key.toUpperCase())}</span>
            <b>{pct(value)}</b>
          </div>
        ))}
      </section>

      {bins.length > 1 && (
        <section className="impact-block impact-round">
          <h2>{t('dc_timing', 'When I kill and die')}</h2>
          <Timing
            bins={bins}
            kills={(timing.kills as number[]) ?? []}
            deaths={(timing.deaths as number[]) ?? []}
            upName={t('col_kills', 'Kills')}
            downName={t('col_deaths', 'Deaths')}
          />
        </section>
      )}
    </div>
  )
}
