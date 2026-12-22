import { useCallback, useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../lib/api'
import { useTranslations } from '../../lib/i18n'
import { ReplayCanvas } from '../../components/ReplayCanvas'
import { type Row } from './model'
import { withRound } from './replayParams'

export function Replay({ demoId, rounds }: { demoId: string; rounds: Row[] }) {
  const { t, language } = useTranslations()
  const [params, setParams] = useSearchParams()
  const round = Number(params.get('round') ?? rounds[0]?.round ?? 1)
  // the renderer remounts when its callback changes, so the callback stays the same
  const latestSetParams = useRef(setParams)
  useEffect(() => {
    latestSetParams.current = setParams
  })
  const setRound = useCallback((next: number) => latestSetParams.current((current) => withRound(current, next), { replace: true }), [])
  const tick = params.get('tick')
  const victim = params.get('victim')
  const replay = useQuery({
    queryKey: ['match-replay', demoId, round, language, tick, victim],
    queryFn: () => {
      const query = new URLSearchParams({ lang: language })
      if (tick) query.set('tick', tick)
      if (victim) query.set('victim', victim)
      return api<Record<string, unknown>>(`/api/matches/${encodeURIComponent(demoId)}/replay/${round}/payload?${query.toString()}`)
    },
    enabled: rounds.length > 0,
  })
  return (
    <>
      {replay.isLoading && <div className="state-panel">{t('loading_replay', 'Loading round timeline…')}</div>}
      {replay.error && <div className="state-panel state-error">{replay.error.message}</div>}
      {replay.data && <ReplayCanvas payload={replay.data} onRound={setRound} />}
    </>
  )
}
