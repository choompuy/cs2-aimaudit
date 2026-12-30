import { enumLabel } from '../../lib/cells'
import { fmtPct } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { RowsTable } from '../../components/RowsTable'
import { Panel, StatTiles, tier, Columns, Split } from '../../components/viz'
import { type DataRow, Funnel, SectionTitle, obj, rows, num } from './shared'

export function DuelsModule({ data, byBand, byType }: { data: DataRow; byBand: DataRow[]; byType: DataRow[] }) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const cond = obj(data.cond)
  return (
    <>
      <DuelTiles first={rows(cond.by_first)} classified={num(data.classified)} t={t} />
      <WinRateAndLosses cond={cond} loss={data.loss} empty={empty} t={t} />
      <DuelTables byBand={byBand} byType={byType} t={t} />
      <FunnelAndFirstShot cond={cond} funnel={data.funnel} empty={empty} t={t} />
    </>
  )
}

type DuelProps = { t: Translate }

function DuelTiles({ first, classified, t }: DuelProps & { first: DataRow[]; classified: number | null }) {
  const mine = first.find((r) => r.case === 'me')
  const theirs = first.find((r) => r.case === 'opp')
  const total = first.reduce((sum, r) => sum + (num(r.n) ?? 0), 0)
  const wins = first.reduce((sum, r) => sum + (num(r.wins) ?? 0), 0)
  return (
    <StatTiles
      items={[
        { key: 'n', label: t('module_duels', 'duels'), value: String(total), sub: `${wins} ${t('wins', 'Wins').toLowerCase()}` },
        {
          key: 'wr',
          label: t('dc_wr_of_duels', 'Duel win rate'),
          value: fmtPct(total ? (wins / total) * 100 : null, 0),
          tone: tier(total ? (wins / total) * 100 : null, 55, 45),
        },
        {
          key: 'me',
          label: `${t('first_shooter', 'First shooter')}: ${t('first_me', 'me')}`,
          value: fmtPct(num(mine?.wr), 0),
          sub: `${mine?.wins ?? 0}/${mine?.n ?? 0}`,
          tone: tier(num(mine?.wr), 55, 45),
        },
        {
          key: 'opp',
          label: `${t('first_shooter', 'First shooter')}: ${t('first_opponent', 'opponent')}`,
          value: fmtPct(num(theirs?.wr), 0),
          sub: `${theirs?.wins ?? 0}/${theirs?.n ?? 0}`,
          tone: tier(num(theirs?.wr), 55, 45),
        },
        {
          key: 'cls',
          label: t('dc_classified_share', 'classified: {v}').replace(': {v}', ''),
          value: fmtPct((classified ?? 0) * 100, 0),
        },
      ]}
    />
  )
}

function WinRateAndLosses({ cond, loss, empty, t }: DuelProps & { cond: DataRow; loss: unknown; empty: string }) {
  return (
    <div className="panel-grid">
      <Panel
        className="span-3"
        help={t('help_dc_wr_by_band', 'The share of duels you win at close, middle and long range.')}
        title={t('dc_wr_by_band', 'Win rate by distance')}
        aside={t('dc_wr_short', 'WR')}
      >
        <Columns empty={empty} max={100} items={winRateItems(cond.by_band, 'band', t)} />
      </Panel>
      <Panel
        className="span-3"
        help={t('help_dc_why_lose', 'Every lost duel is given one most likely reason. The bar is the whole of your losses.')}
        title={t('dc_why_lose', 'Why I lose duels')}
        aside={t('dc_share_title', 'Share of lost duels, %')}
      >
        <Split empty={empty} items={lossItems(loss, t)} />
      </Panel>
    </div>
  )
}

function DuelTables({ byBand, byType, t }: DuelProps & { byBand: DataRow[]; byType: DataRow[] }) {
  return (
    <>
      <section className="content-section duel-table">
        <SectionTitle
          help={t('help_duels_distance_bands', 'The duel numbers for each distance.')}
          title={t('duels_distance_bands', 'Duel distance bands')}
        />
        <RowsTable
          settingsKey="dashboard-duels-distance"
          rows={byBand}
          columns={[
            ['band', t('col_distance', 'Distance')],
            ['duels', t('duel_count', 'Duels')],
            ['kd', t('m_kd', 'K/D')],
            ['hs_pct', t('headshots', 'Headshots')],
            ['open_win_pct', t('opening_win_rate', 'Opening win rate')],
            ['err_med', t('median_error', 'Median error')],
            ['dur_med', t('median_duration', 'Median duration')],
          ]}
        />
      </section>
      <section className="content-section duel-table">
        <SectionTitle help={t('help_duels_types', 'Opening duels of a round, trades and the rest.')} title={t('duels_types', 'Duel types')} />
        <RowsTable
          settingsKey="dashboard-duels-types"
          rows={byType}
          columns={[
            ['type', t('type', 'Type')],
            ['duels', t('duel_count', 'Duels')],
            ['kd', t('m_kd', 'K/D')],
            ['hs_pct', t('headshots', 'Headshots')],
            ['open_win_pct', t('opening_win_rate', 'Opening win rate')],
            ['traded', t('trades', 'Trades')],
          ]}
        />
      </section>
    </>
  )
}

function FunnelAndFirstShot({ cond, funnel, empty, t }: DuelProps & { cond: DataRow; funnel: unknown; empty: string }) {
  return (
    <div className="panel-grid">
      <Panel
        className="span-3"
        help={t('help_dc_trade_funnel', 'Of your deaths: how many happened close to a teammate, and how many of those were avenged.')}
        title={t('dc_trade_funnel', 'Trade funnel')}
      >
        <Funnel value={funnel} t={t} />
      </Panel>
      <Panel
        className="span-3"
        help={t('help_dc_who_first', 'Your win share when you fired first and when the opponent did.')}
        title={t('dc_who_first', 'Who fired first')}
        aside={t('dc_wr_of_duels', 'Duel win rate')}
      >
        <Columns empty={empty} max={100} items={winRateItems(cond.by_first, 'case', t)} />
      </Panel>
    </div>
  )
}

function winRateItems(value: unknown, field: 'band' | 'case', t: Translate) {
  return rows(value).map((r) => ({
    key: String(r[field]),
    label: enumLabel(field, String(r[field]), t),
    value: num(r.wr),
    text: fmtPct(num(r.wr), 0),
    sub: `${r.wins ?? 0}/${r.n ?? 0}`,
    tone: tier(num(r.wr), 55, 45),
  }))
}

function lossItems(value: unknown, t: Translate) {
  return rows(value)
    .sort((a, b) => (num(b.n) ?? 0) - (num(a.n) ?? 0))
    .map((r) => ({ key: String(r.cause), label: enumLabel('cause', String(r.cause), t), value: num(r.n) }))
}
