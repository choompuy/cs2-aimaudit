import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '../../components/Controls'
import { Panel } from '../../components/viz'
import { type Translate } from '../../lib/i18n'
import { CompareRows, type CompareRow } from './CompareRows'
import { duelSummary, type SideSummary } from './duelStats'
import { type Duel, type DuelSide, type MatchBundle } from './model'
import { useReplayTarget } from './replayTarget'

type Metric = [keyof SideSummary, string, string, string, boolean]
// key, i18n key, fallback, unit, true when less is better
const METRICS: Metric[] = [
  ['wins', 'du_won', 'Duels won', '', false],
  ['first', 'du_shot_first', 'Shot first', '%', false],
  ['reaction_ms', 'du_reaction', 'Reaction', ' ms', true],
  ['damage_ms', 'du_ttd', 'Time to damage', ' ms', true],
  ['aim_err', 'dash_aim_err', 'Aim error', '°', true],
  ['still', 'du_still', 'Still at 1st shot', '%', false],
  ['counter_strafe', 'm_cs', 'Counter-strafe', '%', false],
  ['accuracy', 'col_accuracy', 'Accuracy', '%', false],
  ['damage', 'damage', 'Damage', '', false],
]

const text = (value: number | null, unit: string) => (value == null ? '—' : `${Number.isInteger(value) ? value : value.toFixed(1)}${unit}`)

/** You against one opponent (or all of them): the same numbers for both sides. */
export function DuelCompare({ duels, you, them, t }: { duels: Duel[]; you: string; them: string; t: Translate }) {
  const summary = duelSummary(duels)
  const rows = METRICS.flatMap(([key, label, fallback, unit, lower]): CompareRow[] => {
    const a = summary.me[key]
    const b = summary.them[key]
    if (a == null && b == null) return []
    const better = a == null || b == null || a === b ? null : a < b === lower ? 'a' : 'b'
    return [{ key, label: t(label, fallback), a: a ?? 0, b: b ?? 0, textA: text(a, unit), textB: text(b, unit), better }]
  })
  return (
    <Panel
      className="team-compare duel-compare"
      title={t('du_compare', 'Head to head')}
      aside={
        <>
          <span className="team-key">{you}</span>
          <span className="team-key">{them}</span>
        </>
      }
    >
      <CompareRows rows={rows} />
      <p className="table-hint">
        {t('du_sight_note', 'Reaction and time to damage count from the moment the game marks the opponent as seen: estimates.')}
      </p>
    </Panel>
  )
}

/** "me / them" in one cell, the better of the two marked. */
function Pair({ me, them, unit, lower }: { me: number | null; them: number | null; unit: string; lower?: boolean }) {
  const better = me == null || them == null || me === them ? null : me < them === Boolean(lower) ? 'me' : 'them'
  return (
    <td>
      <b className={better === 'me' ? 'up' : undefined}>{text(me, unit)}</b>
      <small className={better === 'them' ? 'down' : undefined}> / {text(them, unit)}</small>
    </td>
  )
}

function Stop({ side, t }: { side: DuelSide; t: Translate }) {
  if (!side.stop) return <span className="stop-mark">—</span>
  const [mark, key, fallback] = side.counter_strafe
    ? ['⇄', 'du_stop_counter', 'counter-strafed']
    : side.stop === 'moving'
      ? ['➜', 'du_stop_moving', 'moving']
      : ['■', 'du_stop_still', 'still']
  const title = `${t(key, fallback)} · ${side.speed ?? '—'} u/s`
  return (
    <span className={`stop-mark ${side.stop === 'moving' ? 'down' : 'up'}`} title={title} aria-label={title}>
      {mark}
    </span>
  )
}

/** How many duels are listed before "show all". */
const SHOWN = 10

/** Every duel: who killed with what, and how each side got there. A row opens the replay. */
export function DuelList({
  duels,
  replay,
  demoId,
  t,
}: {
  duels: Duel[]
  replay: MatchBundle['tabs']['duels']['replay']
  demoId: string
  t: Translate
}) {
  const navigate = useNavigate()
  const openReplay = useReplayTarget((state) => state.open)
  const [all, setAll] = useState(false)
  const open = (duel: Duel) => {
    const go = replay[String(duel.tick)]
    if (go) {
      openReplay(go)
      navigate(`/match/${encodeURIComponent(demoId)}/replay`)
    }
  }
  return (
    <Panel className="duel-list" title={t('du_every', 'Duel by duel')} aside={t('du_pair_note', 'you / opponent')}>
      <table className="mini-table">
        <thead>
          <tr>
            <th>{t('col_round', 'Round')}</th>
            <th>{t('du_who', 'Who killed')}</th>
            <th>{t('du_reaction', 'Reaction')}</th>
            <th>{t('du_ttd', 'Time to damage')}</th>
            <th>{t('dash_aim_err', 'Aim error')}</th>
            <th>{t('m_cs', 'Counter-strafe')}</th>
            <th>{t('du_hits', 'Hits / shots')}</th>
            <th>{t('damage', 'Damage')}</th>
          </tr>
        </thead>
        <tbody>
          {duels.slice(0, all ? undefined : SHOWN).map((duel) => {
            const won = duel.result === 'kill'
            const killer = won ? duel.weapon : (duel.opp_weapon ?? duel.weapon)
            const tags = [duel.headshot ? 'HS' : '', ...duel.flags.map((flag) => t(`du_flag_${flag}`, flag))].filter(Boolean)
            return (
              <tr
                key={`${duel.tick}-${duel.opponent}`}
                className={won ? 'won' : 'lost'}
                tabIndex={0}
                onClick={() => open(duel)}
                onKeyDown={(event) => event.key === 'Enter' && open(duel)}
              >
                <td>{duel.round}</td>
                <td>
                  <span className="duel-who">
                    <b>{won ? t('du_you', 'You') : duel.name}</b>
                    <span aria-hidden="true">→</span>
                    <b>{won ? duel.name : t('du_you', 'You')}</b>
                  </span>
                  <small>
                    {[killer, duel.distance == null ? '' : `${duel.distance} u`, duel.place, ...tags].filter(Boolean).join(' · ')}
                    {duel.first === 'me'
                      ? ` · ${t('du_first_me', 'you shot first')}`
                      : duel.first === 'opponent'
                        ? ` · ${t('du_first_them', 'they shot first')}`
                        : ''}
                  </small>
                </td>
                <Pair me={duel.me.reaction_ms} them={duel.them.reaction_ms} unit=" ms" lower />
                <Pair me={duel.me.damage_ms} them={duel.them.damage_ms} unit=" ms" lower />
                <Pair me={duel.me.aim_err} them={duel.them.aim_err} unit="°" lower />
                <td>
                  <Stop side={duel.me} t={t} /> / <Stop side={duel.them} t={t} />
                </td>
                <td>
                  <b>
                    {duel.me.hits}/{duel.me.shots}
                  </b>
                  <small>
                    {' '}
                    / {duel.them.hits}/{duel.them.shots}
                  </small>
                </td>
                <Pair me={duel.me.damage} them={duel.them.damage} unit="" />
              </tr>
            )
          })}
        </tbody>
      </table>
      {duels.length > SHOWN && (
        <Button scale="sm" onClick={() => setAll(!all)}>
          {all ? t('du_show_less', 'Show fewer') : `${t('du_show_all', 'Show all')} (${duels.length})`}
        </Button>
      )}
    </Panel>
  )
}
