import { useNavigate, useSearchParams } from 'react-router-dom'
import { type Translate } from '../../lib/i18n'
import { HeadToHead } from './HeadToHead'
import { matchups } from './lobby'
import { DataTable } from '../../components/DataTable'
import { type MatchBundle } from './model'
import { withDuel } from './replayParams'

export function Duels({ data, demoId, t }: { data: MatchBundle['tabs']['duels']; demoId: string; t: Translate }) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  if (!data.table) return <div className="state-panel">{t('du_none', 'No duels for this selection.')}</div>
  return (
    <>
      <div className="panel-grid">
        <HeadToHead title={t('match_by_opponent', 'Against each opponent')} items={matchups(data.table, 'opponent')} t={t} />
        <HeadToHead title={t('match_by_weapon', 'By weapon')} items={matchups(data.table, 'weapon')} t={t} />
      </div>
      <div className="section-heading">
        <h2>{t('tab_duels', 'Duels')}</h2>
      </div>
      <DataTable
        payload={data.table}
        settingsKey="match-duels"
        onRowClick={(row) => {
          const go = data.replay[row.k]
          if (go) navigate(`/match/${encodeURIComponent(demoId)}/replay?${withDuel(params, go).toString()}`)
        }}
      />
      <p className="table-hint">{t('du_click_hint', 'Click a duel to open it in the 2D replay.')}</p>
    </>
  )
}
