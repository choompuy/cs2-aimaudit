import { useState } from 'react'
import { type Translate } from '../../lib/i18n'
import { DuelCompare, DuelList } from './DuelBreakdown'
import { HeadToHead } from './HeadToHead'
import { matchups } from './lobby'
import { type MatchBundle } from './model'

export function Duels({ data, demoId, player, t }: { data: MatchBundle['tabs']['duels']; demoId: string; player: string; t: Translate }) {
  const [picked, setPicked] = useState<string | null>(null)
  if (!data.table || !data.details.length) return <div className="state-panel">{t('du_none', 'No duels for this selection.')}</div>
  // a pick that the filters or another player removed falls back to everybody
  const opponent = data.details.some((d) => d.name === picked) ? picked : null
  const duels = opponent ? data.details.filter((d) => d.name === opponent) : data.details
  return (
    <>
      <div className="panel-grid">
        <HeadToHead
          title={t('match_by_opponent', 'Against each opponent')}
          items={matchups(data.table, 'opponent')}
          selected={opponent}
          onSelect={setPicked}
          t={t}
        />
        <HeadToHead title={t('match_by_weapon', 'By weapon')} items={matchups(data.table, 'weapon')} t={t} />
      </div>
      <DuelCompare duels={duels} you={player} them={opponent ?? t('du_all_opponents', 'All opponents')} t={t} />
      <DuelList duels={duels} replay={data.replay} demoId={demoId} t={t} />
    </>
  )
}
